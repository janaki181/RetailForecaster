import csv
import hashlib
import io
import json
import os
from pathlib import Path
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from openpyxl import load_workbook
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user
from channel_utils import normalize_channel
from database import get_db
from models import (
    ImportJob,
    ImportStagingRow,
    InventoryLog,
    Product,
    Sale,
    ShopMember,
    User,
)

router = APIRouter(prefix="/api/imports", tags=["imports"])

TEMPLATE_HEADERS = ["date", "product_name", "quantity", "price", "sku", "channel"]
INVENTORY_TEMPLATE_HEADERS = [
    "sku",
    "product_name",
    "quantity",
    "price",
    "cost_price",
    "category",
    "location",
    "min_stock",
]
MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_ROWS = 5000
UPLOAD_ROOT = Path(__file__).resolve().parent.parent / "uploads"


def _shop_id_for_user(db: Session, user: User) -> int:
    membership = (
        db.query(ShopMember)
        .filter(ShopMember.user_id == user.id)
        .order_by(ShopMember.created_at.asc())
        .first()
    )
    if not membership:
        raise HTTPException(status_code=400, detail="You are not linked to a shop")
    return membership.shop_id


def _save_upload(shop_id: int, import_id: int, filename: str, content: bytes) -> str:
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name.replace("/", "_").replace("\\", "_")
    stored_name = f"{shop_id}_{import_id}_{safe_name}"
    path = UPLOAD_ROOT / stored_name
    path.write_bytes(content)
    return str(path)


@router.get("/template")
def download_template():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(TEMPLATE_HEADERS)
    writer.writerow(["19/11/2026", "Denim Jeans", "2", "1499.00", "SKU-0001", "In-Store"])
    writer.writerow(["19/11/2026", "Basic T-Shirt", "1", "799.00", "SKU-0002", "Online"])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="retail_sales_template.csv"'},
    )


@router.get("/inventory-template")
def download_inventory_template():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(INVENTORY_TEMPLATE_HEADERS)
    writer.writerow(["SKU-0001", "Denim Jeans", "50", "1499.00", "900.00", "Clothing", "A1", "20"])
    writer.writerow(["SKU-0002", "Basic T-Shirt", "100", "799.00", "450.00", "Clothing", "A2", "30"])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="retail_inventory_template.csv"'},
    )


def _parse_csv(content: bytes) -> tuple[List[str], List[List]]:
    text = content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise HTTPException(status_code=400, detail="The file is empty")
    return [str(value).strip() for value in rows[0]], rows[1:]


def _parse_xlsx(content: bytes) -> tuple[List[str], List[List]]:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    workbook.close()
    if not rows:
        raise HTTPException(status_code=400, detail="The file is empty")
    return [str(value).strip() if value is not None else "" for value in rows[0]], rows[1:]


@router.post("/inventory-preview")
def preview_inventory_import(
    file: UploadFile = File(...),
):
    filename = file.filename or ""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix not in {"csv", "xlsx"}:
        raise HTTPException(status_code=400, detail="Only CSV (.csv) and Excel (.xlsx) files are accepted")

    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB upload limit")
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")

    if suffix == "csv":
        headers, data_rows = _parse_csv(content)
    else:
        headers, data_rows = _parse_xlsx(content)

    if not headers:
        raise HTTPException(status_code=400, detail="The file has no header row")

    clean_headers = [str(header).strip() for header in headers]
    samples = []
    for row in data_rows[:5]:
        samples.append({
            header: "" if value is None else str(value)
            for header, value in zip(clean_headers, list(row) + [""] * len(clean_headers))
        })

    return {
        "filename": filename,
        "headers": clean_headers,
        "sample_rows": samples,
        "target_fields": [
            {"key": "sku", "label": "SKU", "required": False},
            {"key": "product_name", "label": "Product Name", "required": True},
            {"key": "quantity", "label": "Quantity", "required": True},
            {"key": "price", "label": "Price (INR)", "required": False},
            {"key": "cost_price", "label": "Cost Price (INR)", "required": False},
            {"key": "category", "label": "Category", "required": False},
            {"key": "location", "label": "Location / Shelf", "required": False},
            {"key": "min_stock", "label": "Minimum Stock", "required": False},
            {"key": "sale_date", "label": "Sales Date (DD/MM/YYYY)", "required": False},
            {"key": "customer_name", "label": "Customer Name", "required": False},
            {"key": "channel", "label": "Sales Channel", "required": False},
            {"key": "sold_quantity", "label": "Quantity Sold", "required": False},
        ],
    }


@router.post("/sales-preview")
def preview_sales_import(
    file: UploadFile = File(...),
):
    filename = file.filename or ""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix not in {"csv", "xlsx"}:
        raise HTTPException(status_code=400, detail="Only CSV (.csv) and Excel (.xlsx) files are accepted")

    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB upload limit")
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")

    if suffix == "csv":
        headers, data_rows = _parse_csv(content)
    else:
        headers, data_rows = _parse_xlsx(content)

    clean_headers = [str(header).strip() for header in headers]
    sample_rows = [
        {
            header: "" if value is None else str(value)
            for header, value in zip(clean_headers, list(row) + [""] * len(clean_headers))
        }
        for row in data_rows[:5]
    ]
    return {
        "filename": filename,
        "headers": clean_headers,
        "sample_rows": sample_rows,
        "target_fields": [
            {"key": "sale_date", "label": "Sales Date", "required": True},
            {"key": "product_name", "label": "Product Name", "required": False},
            {"key": "sku", "label": "SKU", "required": False},
            {"key": "quantity", "label": "Quantity Sold", "required": True},
            {"key": "price", "label": "Selling Price (INR)", "required": False},
            {"key": "customer_name", "label": "Customer Name", "required": False},
            {"key": "channel", "label": "Sales Channel", "required": False},
            {"key": "status", "label": "Sale Status", "required": False},
        ],
    }


@router.post("/upload")
def upload_import(
    file: UploadFile = File(...),
    mapping_json: str = Form(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filename = file.filename or ""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix not in {"csv", "xlsx"}:
        raise HTTPException(status_code=400, detail="Only CSV (.csv) and Excel (.xlsx) files are accepted")

    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB upload limit")
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")

    if suffix == "csv":
        headers, data_rows = _parse_csv(content)
    else:
        headers, data_rows = _parse_xlsx(content)

    try:
        mapping = json.loads(mapping_json) if mapping_json else {}
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Column mapping is not valid JSON")

    if not isinstance(mapping, dict):
        raise HTTPException(status_code=400, detail="Column mapping must be an object")

    if not mapping.get("product_name") and not mapping.get("sku"):
        raise HTTPException(status_code=400, detail="Map a Product Name or SKU column")
    if not mapping.get("quantity"):
        raise HTTPException(status_code=400, detail="Map a Quantity column")
    if not mapping.get("sale_date"):
        raise HTTPException(status_code=400, detail="Map a Sales Date column")

    missing_headers = [source for source in mapping.values() if source and source not in headers]
    if missing_headers:
        raise HTTPException(
            status_code=400,
            detail=f"Mapped columns are missing from the file: {', '.join(missing_headers)}",
        )

    data_rows = [row for row in data_rows if any(value not in (None, "") for value in row)]
    if len(data_rows) > MAX_ROWS:
        raise HTTPException(status_code=400, detail=f"File exceeds the {MAX_ROWS}-row limit")

    shop_id = _shop_id_for_user(db, user)
    file_hash = hashlib.sha256(content).hexdigest()
    existing = (
        db.query(ImportJob)
        .filter(ImportJob.shop_id == shop_id, ImportJob.file_hash == file_hash)
        .first()
    )
    if existing:
        _save_upload(shop_id, existing.id, existing.filename, content)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DUPLICATE_FILE",
                "message": "This file has already been uploaded for this shop",
                "import_id": existing.id,
                "filename": existing.filename,
                "import_type": existing.import_type,
            },
        )

    job = ImportJob(
        shop_id=shop_id,
        uploaded_by=user.id,
        filename=filename,
        file_hash=file_hash,
        import_type="sales",
        status="processing",
        total_count=len(data_rows),
        accepted_count=0,
        rejected_count=0,
        duplicate_count=0,
    )
    db.add(job)
    db.flush()

    accepted = 0
    rejected = 0

    for offset, row in enumerate(data_rows, start=2):
        values = list(row[: len(headers)])
        values.extend([""] * (len(headers) - len(values)))
        raw_values = {
            header: "" if value is None else str(value)
            for header, value in zip(headers, values)
        }
        staging = ImportStagingRow(
            import_id=job.id,
            row_number=offset,
            raw_values=json.dumps(raw_values, ensure_ascii=False),
            status="pending",
        )
        db.add(staging)

        def mapped_value(field: str) -> str:
            source = mapping.get(field)
            return str(raw_values.get(source, "")).strip() if source else ""

        sku = mapped_value("sku")
        name = mapped_value("product_name")
        quantity_text = mapped_value("quantity")
        price_text = mapped_value("price")
        customer_name = mapped_value("customer_name") or "Unknown Customer"
        channel = normalize_channel(mapped_value("channel") or "In-Store")
        status_text = mapped_value("status") or "Delivered"
        date_text = mapped_value("sale_date")

        reason_code = None
        try:
            quantity = int(float(quantity_text))
            price = float(price_text) if price_text else None
            if quantity <= 0:
                reason_code = "INVALID_QUANTITY"
            try:
                sale_date = datetime.strptime(date_text, "%d/%m/%Y")
            except ValueError:
                try:
                    sale_date = datetime.fromisoformat(date_text)
                except ValueError:
                    reason_code = "INVALID_SALE_DATE"
                    sale_date = None
        except (TypeError, ValueError):
            reason_code = "INVALID_NUMBER"
            quantity = 0
            price = None
            sale_date = None

        if not reason_code and not sku and not name:
            reason_code = "MISSING_PRODUCT"

        status_lookup = {
            "delivered": "Delivered",
            "returned": "Returned",
            "shipped": "Shipped",
            "packed": "Packed",
            "processing": "Processing",
        }
        status = status_lookup.get(status_text.lower(), "Delivered")

        if reason_code:
            rejected += 1
            staging.status = "rejected"
            staging.reason_code = reason_code
            continue

        product = None
        if sku:
            product = db.query(Product).filter(Product.sku == sku).first()
        if not product and name:
            product = db.query(Product).filter(func.lower(Product.name) == name.lower()).first()
        if not product:
            count = db.query(Product).count()
            generated_sku = sku or f"SKU-{count + 1:04d}"
            product = Product(
                sku=generated_sku,
                name=name or generated_sku,
                category="Accessories",
                price=price or 0.0,
                cost_price=price or 0.0,
                stock=0,
                min_stock=0,
                location=None,
                season_tag="all-season",
            )
            db.add(product)
            db.flush()
        elif price is not None:
            product.price = price

        revenue = quantity * (price if price is not None else product.price)
        db.add(
            Sale(
                product_id=product.id,
                customer_name=customer_name,
                channel=channel,
                quantity=quantity,
                revenue=revenue,
                status=status,
                sale_date=sale_date,
            )
        )

        if status in {"Delivered", "Shipped", "Packed", "Processing"}:
            change = -quantity
            product.stock = max(0, product.stock + change)
            db.add(
                InventoryLog(
                    product_id=product.id,
                    change_qty=change,
                    reason="Sales Import",
                    timestamp=sale_date,
                )
            )

        accepted += 1
        staging.status = "accepted"
        staging.parsed_values = json.dumps({
            "sale_date": str(sale_date.date()),
            "product_name": product.name,
            "sku": product.sku,
            "quantity": quantity,
            "price": revenue / quantity,
            "customer_name": customer_name,
            "channel": channel,
            "status": status,
        }, ensure_ascii=False)

    job.accepted_count = accepted
    job.rejected_count = rejected
    job.status = "completed" if rejected == 0 else "completed_with_errors"
    job.completed_at = datetime.utcnow()
    db.commit()
    db.refresh(job)
    _save_upload(shop_id, job.id, filename, content)
    return {
        "id": job.id,
        "filename": job.filename,
        "status": status,
        "total": job.total_count,
        "accepted": job.accepted_count,
        "rejected": job.rejected_count,
        "duplicate": job.duplicate_count,
    }


@router.post("/inventory-upload")
def upload_inventory_import(
    file: UploadFile = File(...),
    mapping_json: str = Form(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filename = file.filename or ""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix not in {"csv", "xlsx"}:
        raise HTTPException(status_code=400, detail="Only CSV (.csv) and Excel (.xlsx) files are accepted")

    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB upload limit")
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")

    if suffix == "csv":
        headers, data_rows = _parse_csv(content)
    else:
        headers, data_rows = _parse_xlsx(content)

    try:
        mapping = json.loads(mapping_json) if mapping_json else {}
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Column mapping is not valid JSON")

    if not isinstance(mapping, dict):
        raise HTTPException(status_code=400, detail="Column mapping must be an object")

    if not mapping.get("product_name") or not mapping.get("quantity"):
        raise HTTPException(
            status_code=400,
            detail="Map at least the Product Name and Quantity columns",
        )

    missing_headers = [source for source in mapping.values() if source and source not in headers]
    if missing_headers:
        raise HTTPException(
            status_code=400,
            detail=f"Mapped columns are missing from the file: {', '.join(missing_headers)}",
        )

    data_rows = [row for row in data_rows if any(value not in (None, "") for value in row)]
    if len(data_rows) > MAX_ROWS:
        raise HTTPException(status_code=400, detail=f"File exceeds the {MAX_ROWS}-row limit")

    shop_id = _shop_id_for_user(db, user)
    file_hash = hashlib.sha256(content).hexdigest()
    existing = (
        db.query(ImportJob)
        .filter(ImportJob.shop_id == shop_id, ImportJob.file_hash == file_hash)
        .first()
    )
    if existing:
        _save_upload(shop_id, existing.id, existing.filename, content)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DUPLICATE_FILE",
                "message": "This file has already been uploaded for this shop",
                "import_id": existing.id,
                "filename": existing.filename,
                "import_type": existing.import_type,
            },
        )

    job = ImportJob(
        shop_id=shop_id,
        uploaded_by=user.id,
        filename=filename,
        file_hash=file_hash,
        import_type="inventory",
        status="processing",
        total_count=len(data_rows),
        accepted_count=0,
        rejected_count=0,
        duplicate_count=0,
    )
    db.add(job)
    db.flush()

    accepted = 0
    rejected = 0
    duplicate = 0

    for offset, row in enumerate(data_rows, start=2):
        values = list(row[: len(headers)])
        values.extend([""] * (len(headers) - len(values)))
        raw_values = {
            header: "" if value is None else str(value)
            for header, value in zip(headers, values)
        }

        staging = ImportStagingRow(
            import_id=job.id,
            row_number=offset,
            raw_values=json.dumps(raw_values, ensure_ascii=False),
            status="pending",
        )
        db.add(staging)

        def mapped_value(field: str) -> str:
            source = mapping.get(field)
            return str(raw_values.get(source, "")).strip() if source else ""

        sku = mapped_value("sku")
        name = mapped_value("product_name")
        quantity_text = mapped_value("quantity")
        price_text = mapped_value("price")
        cost_text = mapped_value("cost_price")
        category = mapped_value("category") or "Accessories"
        location = mapped_value("location") or None
        min_stock_text = mapped_value("min_stock")
        sale_date_text = mapped_value("sale_date")
        customer_name = mapped_value("customer_name") or "Opening Stock"
        channel = normalize_channel(mapped_value("channel") or "In-Store")
        sold_quantity_text = mapped_value("sold_quantity")

        reason_code = None
        try:
            quantity = int(quantity_text)
            price = float(price_text) if price_text else 0.0
            cost_price = float(cost_text) if cost_text else price
            min_stock = int(min_stock_text) if min_stock_text else 0
            sold_quantity = int(sold_quantity_text) if sold_quantity_text else quantity
            sale_date = None
            if sale_date_text:
                sale_date = datetime.strptime(sale_date_text, "%d/%m/%Y")
            if not sku:
                reason_code = "MISSING_SKU"
            elif not name:
                reason_code = "MISSING_PRODUCT_NAME"
            elif quantity < 0:
                reason_code = "INVALID_QUANTITY"
            elif price < 0:
                reason_code = "INVALID_PRICE"
            elif cost_price < 0:
                reason_code = "INVALID_COST_PRICE"
            elif min_stock < 0:
                reason_code = "INVALID_MIN_STOCK"
            elif sold_quantity < 0:
                reason_code = "INVALID_SOLD_QUANTITY"
        except (TypeError, ValueError):
            reason_code = "INVALID_NUMBER"
            if sale_date_text:
                try:
                    datetime.strptime(sale_date_text, "%d/%m/%Y")
                except ValueError:
                    reason_code = "INVALID_SALE_DATE"
            quantity = 0
            price = 0.0
            cost_price = 0.0
            min_stock = 0
            sold_quantity = 0
            sale_date = None

        if reason_code:
            rejected += 1
            staging.status = "rejected"
            staging.reason_code = reason_code
            continue

        if not sku:
            count = db.query(Product).count()
            sku = f"SKU-{count + 1:04d}"
            while db.query(Product).filter(Product.sku == sku).first():
                count += 1
                sku = f"SKU-{count + 1:04d}"

        product = db.query(Product).filter(Product.sku == sku).first()
        if product:
            product.name = name
            product.category = category
            product.price = price
            product.cost_price = cost_price
            product.location = location
            product.min_stock = min_stock
            product.stock += quantity
            db.add(
                InventoryLog(
                    product_id=product.id,
                    change_qty=quantity,
                    reason="Inventory Import",
                )
            )
            result = "accepted"
        else:
            product = Product(
                sku=sku,
                name=name,
                category=category,
                price=price,
                cost_price=cost_price,
                stock=quantity,
                min_stock=min_stock,
                location=location,
                season_tag="all-season",
            )
            db.add(product)
            db.flush()
            db.add(
                InventoryLog(
                    product_id=product.id,
                    change_qty=quantity,
                    reason="Inventory Import",
                )
            )
            result = "accepted"

        if sale_date is not None and sold_quantity > 0:
            db.add(
                Sale(
                    product_id=product.id,
                    customer_name=customer_name,
                    channel=channel,
                    quantity=sold_quantity,
                    revenue=sold_quantity * price,
                    status="Delivered",
                    sale_date=sale_date,
                )
            )

        accepted += 1
        staging.status = result
        staging.parsed_values = json.dumps(
            {
                "sku": sku,
                "product_name": name,
                "quantity": quantity,
                "price": price,
                "cost_price": cost_price,
                "category": category,
                "location": location,
                "min_stock": min_stock,
                "sale_date": str(sale_date.date()) if sale_date else None,
                "customer_name": customer_name,
                "channel": channel,
                "sold_quantity": sold_quantity,
            },
            ensure_ascii=False,
        )

    job.accepted_count = accepted
    job.rejected_count = rejected
    job.duplicate_count = duplicate
    job.status = "completed" if rejected == 0 else "completed_with_errors"
    job.completed_at = datetime.utcnow()
    db.commit()
    db.refresh(job)
    _save_upload(shop_id, job.id, filename, content)

    return {
        "id": job.id,
        "filename": job.filename,
        "status": job.status,
        "total": job.total_count,
        "accepted": job.accepted_count,
        "rejected": job.rejected_count,
        "duplicate": job.duplicate_count,
    }


@router.post("/files/upload")
def upload_general_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filename = file.filename or ""
    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 5 MB upload limit")
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")

    shop_id = _shop_id_for_user(db, user)
    file_hash = hashlib.sha256(content).hexdigest()
    existing = (
        db.query(ImportJob)
        .filter(ImportJob.shop_id == shop_id, ImportJob.file_hash == file_hash)
        .first()
    )
    if existing:
        _save_upload(shop_id, existing.id, existing.filename, content)
        raise HTTPException(
            status_code=409,
            detail={
                "code": "DUPLICATE_FILE",
                "message": "This file has already been uploaded for this shop",
                "import_id": existing.id,
                "filename": existing.filename,
                "import_type": existing.import_type,
            },
        )

    job = ImportJob(
        shop_id=shop_id,
        uploaded_by=user.id,
        filename=filename,
        file_hash=file_hash,
        import_type="file",
        status="completed",
        total_count=0,
        accepted_count=0,
        rejected_count=0,
        duplicate_count=0,
        completed_at=datetime.utcnow(),
    )
    db.add(job)
    db.flush()
    _save_upload(shop_id, job.id, filename, content)
    db.commit()
    return {"id": job.id, "filename": job.filename, "status": job.status}


@router.get("/files")
def list_import_files(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    shop_id = _shop_id_for_user(db, user)
    jobs = (
        db.query(ImportJob)
        .filter(ImportJob.shop_id == shop_id)
        .order_by(ImportJob.created_at.desc())
        .all()
    )
    out = []
    for job in jobs:
        suffix = job.filename.lower().rsplit(".", 1)[-1] if "." in job.filename else ""
        safe_name = Path(job.filename).name.replace("/", "_").replace("\\", "_")
        path = UPLOAD_ROOT / f"{shop_id}_{job.id}_{safe_name}"
        size = path.stat().st_size if path.exists() else 0
        status = job.status if path.exists() or job.status != "completed" else "stored_file_missing"
        out.append({
            "id": job.id,
            "filename": job.filename,
            "type": job.import_type,
            "status": status,
            "extension": suffix,
            "size": size,
            "stored": path.exists(),
            "created_at": job.created_at,
            "accepted": job.accepted_count,
            "rejected": job.rejected_count,
        })
    return out


@router.get("/files/{import_id}/preview")
def preview_import_file(
    import_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    shop_id = _shop_id_for_user(db, user)
    job = db.query(ImportJob).filter(ImportJob.id == import_id, ImportJob.shop_id == shop_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="File not found")

    safe_name = Path(job.filename).name.replace("/", "_").replace("\\", "_")
    path = UPLOAD_ROOT / f"{shop_id}_{job.id}_{safe_name}"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file is missing")

    suffix = job.filename.lower().rsplit(".", 1)[-1] if "." in job.filename else ""
    content = path.read_bytes()
    if suffix == "csv":
        headers, rows = _parse_csv(content)
    elif suffix == "xlsx":
        headers, rows = _parse_xlsx(content)
    else:
        raise HTTPException(status_code=400, detail="Preview is available only for CSV and XLSX files")

    sample_rows = [
        {
            header: "" if value is None else str(value)
            for header, value in zip(headers, list(row) + [""] * len(headers))
        }
        for row in rows[:10]
    ]
    return {
        "id": job.id,
        "filename": job.filename,
        "headers": headers,
        "sample_rows": sample_rows,
        "row_count": len(rows),
    }


@router.get("/files/{import_id}/download")
def download_import_file(
    import_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    shop_id = _shop_id_for_user(db, user)
    job = db.query(ImportJob).filter(ImportJob.id == import_id, ImportJob.shop_id == shop_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="File not found")

    safe_name = Path(job.filename).name.replace("/", "_").replace("\\", "_")
    path = UPLOAD_ROOT / f"{shop_id}_{job.id}_{safe_name}"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file is missing")
    return FileResponse(path, filename=job.filename)


@router.delete("/files/{import_id}")
def delete_import_file(
    import_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    shop_id = _shop_id_for_user(db, user)
    job = db.query(ImportJob).filter(ImportJob.id == import_id, ImportJob.shop_id == shop_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="File not found")

    # Remove only the website's database record. Keep the uploaded file on disk;
    # in local development this upload directory is on the user's own device.
    db.delete(job)
    db.commit()
    return {"deleted": True}


@router.get("/{import_id}")
def get_import(
    import_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    shop_id = _shop_id_for_user(db, user)
    job = db.query(ImportJob).filter(ImportJob.id == import_id, ImportJob.shop_id == shop_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found")
    rows = (
        db.query(ImportStagingRow)
        .filter(ImportStagingRow.import_id == import_id)
        .order_by(ImportStagingRow.row_number.asc())
        .all()
    )
    return {
        "id": job.id,
        "filename": job.filename,
        "status": job.status,
        "total": job.total_count,
        "accepted": job.accepted_count,
        "rejected": job.rejected_count,
        "duplicate": job.duplicate_count,
        "created_at": job.created_at,
        "rows": [
            {
                "row_number": row.row_number,
                "raw_values": json.loads(row.raw_values),
                "parsed_values": json.loads(row.parsed_values) if row.parsed_values else None,
                "status": row.status,
                "reason_code": row.reason_code,
            }
            for row in rows
        ],
    }
