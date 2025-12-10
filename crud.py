from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError
import sys
import os
from models import (
    Product, Category, StockTransaction, StockAdjustment, StockTransfer,
    Supplier, Purchase, PurchaseItem, PurchaseReturn, PurchaseReturnItem,
    PurchaseOrder, PurchaseOrderItem, DebitNote, DebitNoteItem, Customer,
    SalesOrder, SalesOrderItem, SalesReturn, SalesReturnItem, CreditNote,
    CreditNoteItem, Warehouse,
)
from schemas import (
    ProductCreate, ExpiredProduct, LowStockProduct, ExpiredProductList, LowStockList,
    CategoryCreate, CategoryResponse, CategoryList,
    StockCreate, StockUpdate, StockResponse, StockList,
    StockAdjustmentCreate, StockAdjustmentUpdate, StockAdjustmentResponse, StockAdjustmentList,
    StockTransferCreate, StockTransferResponse, StockTransferList, StockTransferBulkImport,
    PurchaseCreate, PurchaseResponse, PurchaseList, PurchaseItemCreate, PurchaseItemResponse,
    PurchaseOrderCreate, PurchaseOrderResponse, PurchaseOrderList, POItemResponse,
    PurchaseReturnCreate, PurchaseReturnResponse, PurchaseReturnList, PurchaseReturnItemResponse,
    PurchaseReturnItemCreate,
    DebitNoteCreate, DebitNoteResponse, DebitNoteList, DebitNoteItemResponse,
    SalesOrderCreate, SalesOrderResponse, SalesOrderList, SalesOrderItemResponse,
    SalesReturnCreate, SalesReturnResponse, SalesReturnList, SalesReturnItemResponse,
    CreditNoteCreate, CreditNoteResponse, CreditNoteList, CreditNoteItemResponse,
    CustomerCreate, CustomerListItem, CustomerResponse, CustomerUpdate, SupplierListItem, SupplierUpdate, SupplierCreate, WarehouseListItem, WarehouseCreate, WarehouseUpdate
)
from datetime import date, timedelta, datetime
import re
from fastapi import HTTPException, UploadFile
import csv
import io
from typing import Union, List, Dict, Any
from sqlalchemy.sql import func
from pydantic import BaseModel
import uuid
from sqlalchemy import func, text
import os
import models



# To (absolute, relative to project root):


def create_product(db: Session, obj_in: Union[ProductCreate, Dict[str, Any]]) -> Product:
    """
    Create a product. Accepts Pydantic ProductCreate or dict.
    Handles flattening of warranties dict into top-level fields.
    Maps schema fields to model (e.g., initial_stock -> quantity, name -> product_name).
    Sets defaults for all optional fields—supports nullable model for easy partial creates.
    No strict required check: Uses defaults to avoid errors.
    Auto-generates slug/SKU with built-in methods (no external deps).
    """
    if isinstance(obj_in, ProductCreate):
        product_dict = obj_in.model_dump(exclude={"warranties"})
        warranties = obj_in.warranties.model_dump() if obj_in.warranties else {}
        product_dict.update(warranties)
    else:  # dict
        product_dict = obj_in.copy()
        warranties = product_dict.pop('warranties', {})
        product_dict.update(warranties)
    
    # Map schema fields to model fields (e.g., if schema uses 'name' or 'initial_stock')
    if 'name' in product_dict:
        product_dict['product_name'] = product_dict.pop('name')
    if 'initial_stock' in product_dict:
        product_dict['quantity'] = product_dict.pop('initial_stock')
    
    # Set defaults for all fields (leverages nullable model—no raises on missing)
    defaults = {
        'store': '',  # Or your default store
        'warehouse': '',  # Or your default warehouse
        'sku': '',  # Will auto-gen below
        'slug': '',  # Will auto-gen below
        'product_name': 'Unnamed Product',  # Fallback
        'selling_type': 'retail',
        'category': 'general',
        'sub_category': '',
        'brand': '',
        'unit': 'unit',
        'barcode_symbology': 'code128',
        'item_code': '',
        'description': '',
        'quantity': 0,
        'price': 0.0,
        'cost': 0.0,
        'hsn_sac': '',
        'tax_amount': 0.0,
        'preference_supply': 'local',
        'tax_type': 'gst',
        'discount_type': 'percentage',
        'discount_value': 0.0,
        'quantity_alert': 0,
        'warranty': '',
        'manufacturer': '',
        'manufactured_date': date.today(),
        'expiry_on': date.today() + timedelta(days=365),  # Default 1 year
    }
    for key, value in defaults.items():
        product_dict.setdefault(key, value)
    
    # Auto-generate slug if missing (built-in: lowercase, replace spaces/non-alphanum with -)
    if not product_dict.get('slug') and product_dict.get('product_name'):
        name_lower = product_dict['product_name'].lower()
        product_dict['slug'] = re.sub(r'[^a-z0-9]+', '-', name_lower).strip('-')
    
    # Auto-generate SKU if missing (simple: date + counter from DB query)
    if not product_dict.get('sku'):
        current_count = db.query(Product).count()
        product_dict['sku'] = f"SKU-{date.today().strftime('%Y%m%d')}-{current_count + 1}"
    
    # Create and save to DB (all nullable, so partial dicts work)
    db_product = Product(**product_dict)
    db.add(db_product)
    db.commit()
    db.refresh(db_product)
    return db_product

# def create_product(db: Session, obj_in: dict):
#     db_product = Product(
#         store=obj_in.store,
#         warehouse=obj_in.warehouse,
#         sku=obj_in.sku,
#         brand=obj_in.brand,
#         description=obj_in.description,
#         quantity=obj_in.quantity,
#         cost=obj_in.cost,
#         hsn_sac=obj_in.hsn_sac,
#         tax_amount=obj_in.tax_amount,
#         quantity_alert=obj_in.quantity_alert,
#         name=obj_in.name,
#         price=obj_in.price,
#         stock=obj_in.initial_stock,
#         category=obj_in.category
#     )
#     db.add(db_product)
#     db.flush()  # Flush to get ID
#     return db_product

def get_product(db: Session, product_id: int):
    return db.query(Product).filter(Product.id == product_id).first()

def get_expired_products(db: Session):
    today = date.today()
    expired = db.query(Product).filter(
        Product.expiry_on < today,
        Product.expiry_on.isnot(None)
    ).all()
    
    expired_list = []
    for product in expired:
        days_expired = (today - product.expiry_on).days
        expired_list.append(
            ExpiredProduct(
                sku=product.sku,
                product_name=product.product_name,
                manufactured_date=product.manufactured_date,
                expiry_date=product.expiry_on,
                days_expired=days_expired,
                warranty=product.warranty,
                manufacturer=product.manufacturer
            )
        )
    return expired_list

def get_low_stock_products(db: Session):
    low_stock = db.query(Product).filter(
        Product.quantity <= Product.quantity_alert,
        Product.quantity_alert > 0
    ).all()
    
    low_stock_list = []
    for product in low_stock:
        shortage = max(0, product.quantity_alert - product.quantity)
        low_stock_list.append(
            LowStockProduct(
                warehouse=product.warehouse,
                store=product.store,
                product_name=product.product_name,
                category=product.category,
                sku=product.sku,
                quantity=product.quantity,
                quantity_alert=product.quantity_alert,
                shortage=shortage
            )
        )
    return low_stock_list

# ✅ CATEGORY FUNCTIONS
def create_category(db: Session, category: CategoryCreate):
    category_slug = category.category_slug
    if not category_slug:
        category_slug = re.sub(r'[^a-zA-Z0-9]', '-', category.category.lower()).strip('-')
    
    existing = db.query(Category).filter(Category.category_slug == category_slug).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Category slug '{category_slug}' already exists")
    
    category_dict = {
        "category": category.category,
        "category_slug": category_slug,
        "status": category.status
    }
    
    db_category = Category(**category_dict)
    db.add(db_category)
    try:
        db.commit()
        db.refresh(db_category)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Category already exists")
    
    return db_category

def get_categories(db: Session, skip: int = 0):
    categories = db.query(Category).offset(skip).all()
    return [CategoryResponse.model_validate(cat) for cat in categories]

def get_category(db: Session, category_id: int):
    return db.query(Category).filter(Category.id == category_id).first()

# ✅ STOCK TRANSACTION CRUD
def create_stock_transaction(db: Session, stock: StockCreate):
    product = db.query(Product).filter(Product.product_name == stock.product_name).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"Product '{stock.product_name}' not found")
    
    db_stock = StockTransaction(
        warehouse=stock.warehouse,
        store=stock.store,
        product_id=product.id,
        product_sku=product.sku,
        quantity=stock.quantity,
        person=stock.person,
        transaction_type="ADD"
    )
    db.add(db_stock)
    db.commit()
    db.refresh(db_stock)
    
    product.quantity += stock.quantity
    db.commit()
    
    return db_stock

def get_stock_transactions(db: Session, skip: int = 0):
    stocks = db.query(StockTransaction).offset(skip).all()
    stock_list = []
    for stock in stocks:
        product = db.query(Product).filter(Product.id == stock.product_id).first()
        stock_list.append(
            StockResponse(
                id=stock.id,
                warehouse=stock.warehouse,
                store=stock.store,
                product_sku=stock.product_sku,
                product_name=product.product_name if product else "DELETED",
                quantity=stock.quantity,
                date=stock.date,
                person=stock.person
            )
        )
    return stock_list

def get_stock_transaction(db: Session, stock_id: int):
    stock = db.query(StockTransaction).filter(StockTransaction.id == stock_id).first()
    if not stock:
        return None
    
    product = db.query(Product).filter(Product.id == stock.product_id).first()
    return StockResponse(
        id=stock.id,
        warehouse=stock.warehouse,
        store=stock.store,
        product_sku=stock.product_sku,
        product_name=product.product_name if product else "DELETED",
        quantity=stock.quantity,
        date=stock.date,
        person=stock.person
    )

def update_stock_transaction(db: Session, stock_id: int, stock_update: StockUpdate):
    db_stock = db.query(StockTransaction).filter(StockTransaction.id == stock_id).first()
    if not db_stock:
        raise HTTPException(status_code=404, detail="Stock transaction not found")
    
    old_qty = db_stock.quantity
    update_data = stock_update.model_dump(exclude_unset=True)
    
    if 'product_sku' in update_data:
        product = db.query(Product).filter(Product.sku == update_data['product_sku']).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product SKU '{update_data['product_sku']}' not found")
        db_stock.product_id = product.id
        db_stock.product_sku = update_data['product_sku']
    
    for field, value in update_data.items():
        if field != 'product_sku':
            setattr(db_stock, field, value)
    
    db.commit()
    db.refresh(db_stock)
    
    if 'quantity' in update_data:
        qty_diff = update_data['quantity'] - old_qty
        product = db.query(Product).filter(Product.id == db_stock.product_id).first()
        if product:
            product.quantity += qty_diff
            db.commit()
    
    product = db.query(Product).filter(Product.id == db_stock.product_id).first()
    return StockResponse(
        id=db_stock.id,
        warehouse=db_stock.warehouse,
        store=db_stock.store,
        product_sku=db_stock.product_sku,
        product_name=product.product_name if product else "DELETED",
        quantity=db_stock.quantity,
        date=db_stock.date,
        person=db_stock.person
    )

def delete_stock_transaction(db: Session, stock_id: int):
    db_stock = db.query(StockTransaction).filter(StockTransaction.id == stock_id).first()
    if not db_stock:
        raise HTTPException(status_code=404, detail="Stock transaction not found")
    
    product = db.query(Product).filter(Product.id == db_stock.product_id).first()
    if product:
        product.quantity -= db_stock.quantity
        db.commit()
    
    db.delete(db_stock)
    db.commit()
    return {"message": "Stock transaction deleted successfully"}

# ✅ STOCK ADJUSTMENT CRUD
def create_stock_adjustment(db: Session, adjustment: StockAdjustmentCreate):
    product = db.query(Product).filter(Product.product_name == adjustment.product_name).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"Product '{adjustment.product_name}' not found")
    
    db_adjustment = StockAdjustment(
        product_id=product.id,
        product_sku=product.sku,
        warehouse=adjustment.warehouse,
        store=adjustment.store,
        quantity=adjustment.quantity,
        reference_number=adjustment.reference_number,
        person=adjustment.person,
        notes=adjustment.notes,
        adjustment_type="ADJUSTMENT"
    )
    db.add(db_adjustment)
    db.commit()
    db.refresh(db_adjustment)
    
    product.quantity += adjustment.quantity
    if product.quantity < 0:
        product.quantity = 0
    db.commit()
    
    return db_adjustment

def get_stock_adjustments(db: Session, skip: int = 0):
    adjustments = db.query(StockAdjustment).offset(skip).all()
    adjustment_list = []
    for adj in adjustments:
        product = db.query(Product).filter(Product.id == adj.product_id).first()
        adjustment_list.append(
            StockAdjustmentResponse(
                id=adj.id,
                warehouse=adj.warehouse,
                store=adj.store,
                product_sku=adj.product_sku,
                product_name=product.product_name if product else "DELETED",
                quantity=adj.quantity,
                reference_number=adj.reference_number,
                date=adj.date,
                person=adj.person,
                notes=adj.notes
            )
        )
    return adjustment_list

def get_stock_adjustment(db: Session, adjustment_id: int):
    adjustment = db.query(StockAdjustment).filter(StockAdjustment.id == adjustment_id).first()
    if not adjustment:
        return None
    
    product = db.query(Product).filter(Product.id == adjustment.product_id).first()
    return StockAdjustmentResponse(
        id=adjustment.id,
        warehouse=adjustment.warehouse,
        store=adjustment.store,
        product_sku=adjustment.product_sku,
        product_name=product.product_name if product else "DELETED",
        quantity=adjustment.quantity,
        reference_number=adjustment.reference_number,
        date=adjustment.date,
        person=adjustment.person,
        notes=adjustment.notes
    )

def update_stock_adjustment(db: Session, adjustment_id: int, adjustment_update: StockAdjustmentUpdate):
    db_adjustment = db.query(StockAdjustment).filter(StockAdjustment.id == adjustment_id).first()
    if not db_adjustment:
        raise HTTPException(status_code=404, detail="Stock adjustment not found")
    
    old_qty = db_adjustment.quantity
    update_data = adjustment_update.model_dump(exclude_unset=True)
    
    if 'product_sku' in update_data:
        product = db.query(Product).filter(Product.sku == update_data['product_sku']).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product SKU '{update_data['product_sku']}' not found")
        db_adjustment.product_id = product.id
        db_adjustment.product_sku = update_data['product_sku']
    
    for field, value in update_data.items():
        if field != 'product_sku':
            setattr(db_adjustment, field, value)
    
    db.commit()
    db.refresh(db_adjustment)
    
    if 'quantity' in update_data:
        qty_diff = update_data['quantity'] - old_qty
        product = db.query(Product).filter(Product.id == db_adjustment.product_id).first()
        if product:
            product.quantity += qty_diff
            db.commit()
    
    product = db.query(Product).filter(Product.id == db_adjustment.product_id).first()
    return StockAdjustmentResponse(
        id=db_adjustment.id,
        warehouse=db_adjustment.warehouse,
        store=db_adjustment.store,
        product_sku=db_adjustment.product_sku,
        product_name=product.product_name if product else "DELETED",
        quantity=db_adjustment.quantity,
        reference_number=db_adjustment.reference_number,
        date=db_adjustment.date,
        person=db_adjustment.person,
        notes=db_adjustment.notes
    )

def delete_stock_adjustment(db: Session, adjustment_id: int):
    db_adjustment = db.query(StockAdjustment).filter(StockAdjustment.id == adjustment_id).first()
    if not db_adjustment:
        raise HTTPException(status_code=404, detail="Stock adjustment not found")
    
    product = db.query(Product).filter(Product.id == db_adjustment.product_id).first()
    if product:
        product.quantity -= db_adjustment.quantity
        db.commit()
    
    db.delete(db_adjustment)
    db.commit()
    return {"message": "Stock adjustment deleted successfully"}

# ✅ STOCK TRANSFER CRUD
def create_stock_transfer(db: Session, transfer: StockTransferCreate):
    product = db.query(Product).filter(Product.product_name == transfer.product_name).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"Product '{transfer.product_name}' not found")
    
    db_transfer = StockTransfer(
        from_warehouse=transfer.from_warehouse,
        to_warehouse=transfer.to_warehouse,
        product_id=product.id,
        product_sku=product.sku,
        quantity=transfer.quantity,
        reference_number=transfer.reference_number,
        notes=transfer.notes,
        status="PENDING"
    )
    db.add(db_transfer)
    db.commit()
    db.refresh(db_transfer)
    
    return db_transfer

def get_stock_transfers(db: Session, skip: int = 0):
    transfers = db.query(StockTransfer).offset(skip).all()
    transfer_list = []
    for t in transfers:
        product = db.query(Product).filter(Product.id == t.product_id).first()
        transfer_list.append(
            StockTransferResponse(
                id=t.id,
                from_warehouse=t.from_warehouse,
                to_warehouse=t.to_warehouse,
                product_sku=t.product_sku,
                product_name=product.product_name if product else "DELETED",
                no_of_products=1,
                quantity=t.quantity,
                reference_number=t.reference_number,
                status=t.status,
                date=t.date,
                notes=t.notes
            )
        )
    return transfer_list

def get_stock_transfer(db: Session, transfer_id: int):
    transfer = db.query(StockTransfer).filter(StockTransfer.id == transfer_id).first()
    if not transfer:
        return None
    
    product = db.query(Product).filter(Product.id == transfer.product_id).first()
    return StockTransferResponse(
        id=transfer.id,
        from_warehouse=transfer.from_warehouse,
        to_warehouse=transfer.to_warehouse,
        product_sku=transfer.product_sku,
        product_name=product.product_name if product else "DELETED",
        no_of_products=1,
        quantity=transfer.quantity,
        reference_number=transfer.reference_number,
        status=transfer.status,
        date=transfer.date,
        notes=transfer.notes
    )

def update_stock_transfer_status(db: Session, transfer_id: int, status: str, shipping_details: str = None):
    db_transfer = db.query(StockTransfer).filter(StockTransfer.id == transfer_id).first()
    if not db_transfer:
        raise HTTPException(status_code=404, detail="Stock transfer not found")
    
    if db_transfer.status == "PENDING" and status == "SHIPPED":
        db_transfer.status = "SHIPPED"
        if shipping_details:
            db_transfer.shipping_details = shipping_details
    elif db_transfer.status == "SHIPPED" and status == "RECEIVED":
        db_transfer.status = "RECEIVED"
        product = db.query(Product).filter(Product.id == db_transfer.product_id).first()
        if product:
            product.quantity -= db_transfer.quantity  # Remove from source (simplified)
            # In a real system, track per-warehouse qty
            db.commit()
    else:
        raise HTTPException(status_code=400, detail="Invalid status transition")
    
    db.commit()
    db.refresh(db_transfer)
    return db_transfer

def delete_stock_transfer(db: Session, transfer_id: int):
    db_transfer = db.query(StockTransfer).filter(StockTransfer.id == transfer_id).first()
    if not db_transfer or db_transfer.status != "PENDING":
        raise HTTPException(status_code=400, detail="Can only delete PENDING transfers")
    
    db.delete(db_transfer)
    db.commit()
    return {"message": "Stock transfer deleted successfully"}

def bulk_import_transfers(db: Session, csv_file: UploadFile):
    content = csv_file.file.read().decode('utf-8')
    csv_reader = csv.DictReader(io.StringIO(content))
    
    created_count = 0
    for row in csv_reader:
        try:
            transfer = StockTransferCreate(
                from_warehouse="Central Warehouse",
                to_warehouse="Branch Store",
                product_sku=row['product_sku'],
                quantity=int(row['quantity']),
                reference_number=f"BULK-{created_count+1}",
                notes=row.get('notes', '')
            )
            create_stock_transfer(db, transfer)
            created_count += 1
        except Exception as e:
            continue
    
    return {"message": f"Successfully imported {created_count} transfers"}

# ✅ SUPPLIER FUNCTIONS
def create_supplier_if_not_exists(db: Session, supplier_name: str):
    supplier = db.query(Supplier).filter(Supplier.supplier_name == supplier_name).first()
    if not supplier:
        supplier = Supplier(supplier_name=supplier_name)
        db.add(supplier)
        db.commit()
        db.refresh(supplier)
    return supplier

# ✅ PURCHASE CRUD
def create_purchase(db: Session, purchase_data: PurchaseCreate):
    supplier = create_supplier_if_not_exists(db, purchase_data.supplier_name)
    
    total_items = 0
    calculated_items = []
    
    for item in purchase_data.items:
        product = db.query(Product).filter(Product.sku == item.product_sku).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product SKU '{item.product_sku}' not found")
        
        item_total = item.quantity * item.cost
        discount_amount = item_total * (item.discount / 100)
        tax_amount = (item_total - discount_amount) * (item.tax / 100)
        unit_cost = item.cost
        total_cost = item_total - discount_amount + tax_amount
        
        calculated_items.append({
            'product_sku': item.product_sku,
            'product_name': product.product_name,
            'quantity': item.quantity,
            'cost': item.cost,
            'discount': item.discount,
            'tax': item.tax,
            'tax_amount': tax_amount,
            'unit_cost': unit_cost,
            'total_cost': total_cost
        })
        total_items += total_cost
    
    grand_total = total_items + purchase_data.order_tax + purchase_data.shipping - purchase_data.order_discount
    due_amount = grand_total
    
    db_purchase = Purchase(
        supplier_id=supplier.id,
        supplier_name=purchase_data.supplier_name,
        reference=purchase_data.reference,
        date=purchase_data.date or datetime.utcnow(),
        status=purchase_data.status or "PENDING",
        order_tax=purchase_data.order_tax or 0,
        order_discount=purchase_data.order_discount or 0,
        shipping=purchase_data.shipping or 0,
        total=grand_total,
        paid=0,
        due=due_amount,
        payment_status="UNPAID",
        description=purchase_data.description
    )
    db.add(db_purchase)
    db.commit()
    db.refresh(db_purchase)
    
    for calc_item in calculated_items:
        db_item = PurchaseItem(
            purchase_id=db_purchase.id,
            product_sku=calc_item['product_sku'],
            product_name=calc_item['product_name'],
            quantity=calc_item['quantity'],
            cost=calc_item['cost'],
            discount=calc_item['discount'],
            tax=calc_item['tax'],
            tax_amount=calc_item['tax_amount'],
            unit_cost=calc_item['unit_cost'],
            total_cost=calc_item['total_cost']
        )
        db.add(db_item)
        product = db.query(Product).filter(Product.sku == calc_item['product_sku']).first()
        if product:
            product.quantity += calc_item['quantity']
            product.cost = calc_item['cost']
    
    db.commit()
    return db_purchase

def get_purchases(db: Session, skip: int = 0):
    purchases = db.query(Purchase).offset(skip).all()
    purchase_list = []
    for purchase in purchases:
        items = db.query(PurchaseItem).filter(PurchaseItem.purchase_id == purchase.id).all()
        purchase_list.append(
            PurchaseResponse(
                id=purchase.id,
                supplier_name=purchase.supplier_name,
                reference=purchase.reference,
                date=purchase.date,
                status=purchase.status,
                total=purchase.total,
                paid=purchase.paid,
                due=purchase.due,
                payment_status=purchase.payment_status,
                order_tax=purchase.order_tax,
                order_discount=purchase.order_discount,
                shipping=purchase.shipping,
                description=purchase.description,
                items=[PurchaseItemResponse(
                    product_sku=item.product_sku,
                    product_name=item.product_name,
                    quantity=item.quantity,
                    cost=item.cost,
                    discount=item.discount,
                    tax=item.tax,
                    tax_amount=item.tax_amount,
                    unit_cost=item.unit_cost,
                    total_cost=item.total_cost
                ) for item in items]
            )
        )
    return purchase_list

def update_purchase_payment(db: Session, purchase_id: int, paid_amount: float):
    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    
    purchase.paid += paid_amount
    purchase.due = purchase.total - purchase.paid
    
    if purchase.due <= 0:
        purchase.payment_status = "PAID"
    elif purchase.paid > 0:
        purchase.payment_status = "PARTIAL"
    
    db.commit()
    db.refresh(purchase)
    return purchase

def create_purchase_item(db: Session, purchase_id: int, item: PurchaseItemCreate):
    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    
    product = db.query(Product).filter(Product.sku == item.product_sku).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"Product SKU '{item.product_sku}' not found")
    
    item_total = item.quantity * item.cost
    discount_amount = item_total * (item.discount / 100)
    tax_amount = (item_total - discount_amount) * (item.tax / 100)
    unit_cost = item.cost
    total_cost = item_total - discount_amount + tax_amount
    
    db_item = PurchaseItem(
        purchase_id=purchase_id,
        product_sku=item.product_sku,
        product_name=product.product_name,
        quantity=item.quantity,
        cost=item.cost,
        discount=item.discount,
        tax=item.tax,
        tax_amount=tax_amount,
        unit_cost=unit_cost,
        total_cost=total_cost
    )
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    
    purchase.total += total_cost
    db.commit()
    
    product.quantity += item.quantity
    product.cost = item.cost
    db.commit()
    
    return db_item

def get_purchase_items(db: Session, purchase_id: int):
    items = db.query(PurchaseItem).filter(PurchaseItem.purchase_id == purchase_id).all()
    return [PurchaseItemResponse(
        product_sku=item.product_sku,
        product_name=item.product_name,
        quantity=item.quantity,
        cost=item.cost,
        discount=item.discount,
        tax=item.tax,
        tax_amount=item.tax_amount,
        unit_cost=item.unit_cost,
        total_cost=item.total_cost
    ) for item in items]

def get_purchase_by_id(db: Session, purchase_id: int):
    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        return None
    
    items = db.query(PurchaseItem).filter(PurchaseItem.purchase_id == purchase_id).all()
    return PurchaseResponse(
        id=purchase.id,
        supplier_name=purchase.supplier_name,
        reference=purchase.reference,
        date=purchase.date,
        status=purchase.status,
        total=purchase.total,
        paid=purchase.paid,
        due=purchase.due,
        payment_status=purchase.payment_status,
        order_tax=purchase.order_tax,
        order_discount=purchase.order_discount,
        shipping=purchase.shipping,
        description=purchase.description,
        items=[PurchaseItemResponse(
            product_sku=item.product_sku,
            product_name=item.product_name,
            quantity=item.quantity,
            cost=item.cost,
            discount=item.discount,
            tax=item.tax,
            tax_amount=item.tax_amount,
            unit_cost=item.unit_cost,
            total_cost=item.total_cost
        ) for item in items]
    )

# ✅ PURCHASE ORDER CRUD
def create_purchase_order(db: Session, order: dict):
    po_number = order.get("po_number")
    if not po_number or db.query(PurchaseOrder).filter(PurchaseOrder.po_number == po_number).first():
        raise HTTPException(status_code=400, detail="PO number must be unique and provided")
    
    expected_delivery_date_str = order.get("expected_delivery_date")
    expected_delivery_date = None
    if expected_delivery_date_str:
        try:
            if isinstance(expected_delivery_date_str, str):
                date_str = expected_delivery_date_str.replace('Z', '+00:00')
                expected_delivery_date = datetime.fromisoformat(date_str)
            else:
                expected_delivery_date = datetime.fromisoformat(expected_delivery_date_str.isoformat())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid expected_delivery_date format: {e}")
    
    supplier_name = order.get("supplier_name")
    supplier = None
    if supplier_name:
        supplier = db.query(Supplier).filter(Supplier.supplier_name == supplier_name).first()
        if not supplier:
            supplier = Supplier(supplier_name=supplier_name)
            db.add(supplier)
            db.commit()
            db.refresh(supplier)
    
    db_po = PurchaseOrder(
        company_name=order.get("company_name"),
        company_address=order.get("company_address"),
        company_contact=order.get("company_contact"),
        company_gstin=order.get("company_gstin"),
        po_number=po_number,
        supplier_id=supplier.id if supplier else None,
        supplier_name=supplier_name,
        supplier_billing_address=order.get("supplier_billing_address"),
        supplier_gstin=order.get("supplier_gstin"),
        supplier_contact_person=order.get("supplier_contact_person"),
        payment_terms=order.get("payment_terms"),
        expected_delivery_date=expected_delivery_date,
        freight_charges=order.get("freight_charges", 0),
        terms_and_conditions=order.get("terms_and_conditions", ""),
        notes=order.get("notes", ""),
        status="DRAFT"
    )
    db.add(db_po)
    db.commit()
    db.refresh(db_po)
    
    subtotal = 0
    total_discount = 0
    total_tax = 0
    items = order.get("items", [])
    for item_data in items:
        description = item_data.get("description")
        product = db.query(Product).filter(Product.product_name == description).first() if description else None
        
        db_item = PurchaseOrderItem(
            purchase_order_id=db_po.id,
            product_id=product.id if product else None,
            product_sku=product.sku if product else None,
            product_name=product.product_name if product else None,
            description=description,
            quantity=item_data.get("quantity", 0),
            unit=item_data.get("unit", ""),
            unit_price=item_data.get("unit_price", 0),
            discount=item_data.get("discount", 0),
            tax=item_data.get("tax", 0),
            total_cost=0
        )
        base_total = db_item.quantity * db_item.unit_price
        item_discount = base_total * (db_item.discount / 100) if db_item.discount else 0
        item_tax = base_total * (db_item.tax / 100) if db_item.tax else 0
        db_item.total_cost = base_total - item_discount + item_tax
        subtotal += base_total
        total_discount += item_discount
        total_tax += item_tax
        db.add(db_item)
    
    db_po.subtotal = subtotal
    db_po.discount = total_discount
    db_po.tax = total_tax
    db_po.grand_total = subtotal - total_discount + total_tax + db_po.freight_charges
    db.commit()
    
    return db_po

def get_purchase_orders(db: Session, skip: int = 0):
    db_orders = db.query(PurchaseOrder).options(
        joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.product)
    ).offset(skip).all()
    
    response_orders = []
    for db_order in db_orders:
        response_items = []
        for idx, db_item in enumerate(db_order.items, start=1):
            product_name = db_item.product.product_name if db_item.product else "Custom Item"
            total = db_item.quantity * db_item.unit_price
            response_items.append(POItemResponse(
                sno=idx,
                description=db_item.description or product_name,
                quantity=db_item.quantity,
                unit=db_item.unit or "",
                unit_price=db_item.unit_price or 0.0,
                discount=db_item.discount or 0.0,
                tax=db_item.tax or 0.0,
                total=total
            ))
        
        response_orders.append(PurchaseOrderResponse(
            id=db_order.id,
            company_name=db_order.company_name,
            company_address=db_order.company_address,
            company_contact=db_order.company_contact,
            company_gstin=db_order.company_gstin,
            po_number=db_order.po_number,
            po_date=db_order.po_date,
            supplier_name=db_order.supplier_name,
            supplier_billing_address=db_order.supplier_billing_address,
            supplier_gstin=db_order.supplier_gstin,
            supplier_contact_person=db_order.supplier_contact_person,
            payment_terms=db_order.payment_terms,
            expected_delivery_date=db_order.expected_delivery_date,
            subtotal=db_order.subtotal,
            discount=db_order.discount,
            tax=db_order.tax,
            freight_charges=db_order.freight_charges,
            grand_total=db_order.grand_total,
            status=db_order.status,
            terms_and_conditions=db_order.terms_and_conditions,
            notes=db_order.notes,
            items=response_items
        ))
    return PurchaseOrderList(orders=response_orders, total_count=len(response_orders))

def get_purchase_order(db: Session, order_id: int):
    order = db.query(PurchaseOrder).options(
        joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.product)
    ).filter(PurchaseOrder.id == order_id).first()
    if not order:
        return None
    
    items = []
    for idx, item in enumerate(order.items, start=1):
        product_name = item.product.product_name if item.product else "Custom Item"
        total = item.total_cost or (item.quantity * item.unit_price)
        items.append(POItemResponse(
            sno=idx,
            description=item.description or product_name,
            quantity=item.quantity,
            unit=item.unit or "",
            unit_price=item.unit_price or 0.0,
            discount=item.discount or 0.0,
            tax=item.tax or 0.0,
            total=total
        ))
    
    return PurchaseOrderResponse(
        id=order.id,
        company_name=order.company_name,
        company_address=order.company_address,
        company_contact=order.company_contact,
        company_gstin=order.company_gstin,
        po_number=order.po_number,
        po_date=order.po_date,
        supplier_name=order.supplier_name,
        supplier_billing_address=order.supplier_billing_address,
        supplier_gstin=order.supplier_gstin,
        supplier_contact_person=order.supplier_contact_person,
        payment_terms=order.payment_terms,
        expected_delivery_date=order.expected_delivery_date,
        subtotal=order.subtotal,
        discount=order.discount,
        tax=order.tax,
        freight_charges=order.freight_charges,
        grand_total=order.grand_total,
        status=order.status,
        terms_and_conditions=order.terms_and_conditions,
        notes=order.notes,
        items=items
    )

def update_purchase_order_status(db: Session, order_id: int, status: str):
    db_order = db.query(PurchaseOrder).filter(PurchaseOrder.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    
    db_order.status = status
    db.commit()
    db.refresh(db_order)
    return db_order

def delete_purchase_order(db: Session, order_id: int):
    db_order = db.query(PurchaseOrder).filter(PurchaseOrder.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    
    db.query(PurchaseOrderItem).filter(PurchaseOrderItem.purchase_order_id == order_id).delete()
    db.delete(db_order)
    db.commit()
    return {"message": "Purchase order deleted successfully"}

# ✅ PURCHASE RETURN CRUD
def create_purchase_return(db: Session, return_data: PurchaseReturnCreate):
    supplier = create_supplier_if_not_exists(db, return_data.supplier_name)
    
    total_items = 0
    calculated_items = []
    
    for item in return_data.items:
        product = db.query(Product).filter(Product.sku == item.product_sku).first()
        if not product or product.quantity < item.quantity:
            raise HTTPException(status_code=400, detail=f"Insufficient stock for {item.product_sku}")
        
        item_total = item.quantity * item.cost
        total_items += item_total
        
        calculated_items.append({
            'product_id': product.id,
            'product_sku': item.product_sku,
            'product_name': product.product_name,
            'image': getattr(item, 'image', None),
            'quantity': item.quantity,
            'cost': item.cost,
            'total_cost': item_total
        })
    
    grand_total = total_items + return_data.order_tax + return_data.shipping - return_data.order_discount
    due_amount = grand_total
    
    db_return = PurchaseReturn(
        supplier_id=supplier.id,
        supplier_name=return_data.supplier_name,
        reference=return_data.reference,
        date=return_data.date or datetime.utcnow(),
        status=return_data.status or "PENDING",
        order_tax=return_data.order_tax or 0,
        order_discount=return_data.order_discount or 0,
        shipping=return_data.shipping or 0,
        total=grand_total,
        paid=0,
        due=due_amount,
        payment_status="UNPAID",
        description=return_data.description
    )
    db.add(db_return)
    db.commit()
    db.refresh(db_return)
    
    for calc_item in calculated_items:
        db_item = PurchaseReturnItem(
            purchase_return_id=db_return.id,
            product_id=calc_item['product_id'],
            product_sku=calc_item['product_sku'],
            product_name=calc_item['product_name'],
            image=calc_item['image'],
            quantity=calc_item['quantity'],
            cost=calc_item['cost'],
            total_cost=calc_item['total_cost']
        )
        db.add(db_item)
        product = db.query(Product).filter(Product.id == calc_item['product_id']).first()
        product.quantity -= calc_item['quantity']
    
    db.commit()
    return db_return

def get_purchase_returns(db: Session, skip: int = 0):
    returns = db.query(PurchaseReturn).offset(skip).all()
    return_list = []
    for ret in returns:
        items = db.query(PurchaseReturnItem).filter(PurchaseReturnItem.purchase_return_id == ret.id).all()
        return_list.append(
            PurchaseReturnResponse(
                id=ret.id,
                supplier_name=ret.supplier_name,
                reference=ret.reference,
                date=ret.date,
                status=ret.status,
                total=ret.total,
                paid=ret.paid,
                due=ret.due,
                payment_status=ret.payment_status,
                order_tax=ret.order_tax,
                order_discount=ret.order_discount,
                shipping=ret.shipping,
                description=ret.description,
                items=[PurchaseReturnItemResponse(
                    product_sku=item.product_sku,
                    product_name=item.product_name,
                    image=item.image,
                    quantity=item.quantity,
                    cost=item.cost,
                    total_cost=item.total_cost
                ) for item in items]
            )
        )
    return return_list

def update_purchase_return_payment(db: Session, return_id: int, paid_amount: float):
    ret = db.query(PurchaseReturn).filter(PurchaseReturn.id == return_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Purchase return not found")
    
    ret.paid += paid_amount
    ret.due = ret.total - ret.paid
    
    if ret.due <= 0:
        ret.payment_status = "PAID"
    elif ret.paid > 0:
        ret.payment_status = "PARTIAL"
    
    db.commit()
    db.refresh(ret)
    return ret

def get_purchase_return_by_id(db: Session, return_id: int):
    ret = db.query(PurchaseReturn).filter(PurchaseReturn.id == return_id).first()
    if not ret:
        return None
    
    items = db.query(PurchaseReturnItem).filter(PurchaseReturnItem.purchase_return_id == return_id).all()
    return PurchaseReturnResponse(
        id=ret.id,
        supplier_name=ret.supplier_name,
        reference=ret.reference,
        date=ret.date,
        status=ret.status,
        total=ret.total,
        paid=ret.paid,
        due=ret.due,
        payment_status=ret.payment_status,
        order_tax=ret.order_tax,
        order_discount=ret.order_discount,
        shipping=ret.shipping,
        description=ret.description,
        items=[PurchaseReturnItemResponse(
            product_sku=item.product_sku,
            product_name=item.product_name,
            image=item.image,
            quantity=item.quantity,
            cost=item.cost,
            total_cost=item.total_cost
        ) for item in items]
    )

def create_purchase_return_item(db: Session, return_id: int, item: PurchaseReturnItemCreate):
    ret = db.query(PurchaseReturn).filter(PurchaseReturn.id == return_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Purchase return not found")
    
    product = db.query(Product).filter(Product.sku == item.product_sku).first()
    if not product or product.quantity < item.quantity:
        raise HTTPException(status_code=400, detail=f"Insufficient stock for {item.product_sku}")
    
    item_total = item.quantity * item.cost
    total_cost = item_total
    
    db_item = PurchaseReturnItem(
        purchase_return_id=return_id,
        product_id=product.id,
        product_sku=item.product_sku,
        product_name=product.product_name,
        image=getattr(item, 'image', None),
        quantity=item.quantity,
        cost=item.cost,
        total_cost=total_cost
    )
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    
    ret.total += total_cost
    db.commit()
    
    product.quantity -= item.quantity
    db.commit()
    
    return db_item

def get_purchase_return_items(db: Session, return_id: int):
    items = db.query(PurchaseReturnItem).filter(PurchaseReturnItem.purchase_return_id == return_id).all()
    return [PurchaseReturnItemResponse(
        product_sku=item.product_sku,
        product_name=item.product_name,
        image=item.image,
        quantity=item.quantity,
        cost=item.cost,
        total_cost=item.total_cost
    ) for item in items]

# ✅ DEBIT NOTE CRUD
def create_debit_note(db: Session, debit_data: dict):
    debit_note_number = debit_data.get("debit_note_number")
    if not debit_note_number or db.query(DebitNote).filter(DebitNote.debit_note_number == debit_note_number).first():
        raise HTTPException(status_code=400, detail="Debit note number must be unique and provided")
    
    supplier_name = debit_data.get("supplier_name")
    supplier = None
    if supplier_name:
        supplier = db.query(Supplier).filter(Supplier.supplier_name == supplier_name).first()
        if not supplier:
            supplier = Supplier(supplier_name=supplier_name)
            db.add(supplier)
            db.commit()
            db.refresh(supplier)
    
    original_invoice_date_str = debit_data.get("original_invoice_date")
    original_invoice_date = None
    if original_invoice_date_str:
        try:
            if isinstance(original_invoice_date_str, str):
                date_str = original_invoice_date_str.replace('Z', '+00:00')
                original_invoice_date = datetime.fromisoformat(date_str)
            else:
                original_invoice_date = datetime.fromisoformat(original_invoice_date_str.isoformat())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid original_invoice_date format: {e}")
    
    total_amount = 0
    items = debit_data.get("items", [])
    for item_data in items:
        item_total = item_data.get("quantity", 0) * item_data.get("unit_price", 0)
        total_amount += item_total
    
    total_credit = total_amount + debit_data.get("gst", 0)
    
    db_debit = DebitNote(
        debit_note_number=debit_note_number,
        original_po_number=debit_data.get("original_po_number"),
        original_invoice_date=original_invoice_date,
        supplier_id=supplier.id if supplier else None,
        supplier_name=supplier_name,
        reason_for_issue=debit_data.get("reason_for_issue"),
        total_amount=total_amount,
        gst=debit_data.get("gst", 0),
        total_credit=total_credit,
        remarks=debit_data.get("remarks", ""),
        authorised_signatory=debit_data.get("authorised_signatory", ""),
        status=debit_data.get("status", "PENDING")
    )
    db.add(db_debit)
    db.commit()
    db.refresh(db_debit)
    
    for idx, item_data in enumerate(items, 1):
        db_item = DebitNoteItem(
            debit_note_id=db_debit.id,
            sno=idx,
            description=item_data.get("description"),
            quantity=item_data.get("quantity", 0),
            unit_price=item_data.get("unit_price", 0),
            amount=item_data.get("quantity", 0) * item_data.get("unit_price", 0)
        )
        db.add(db_item)
    
    db.commit()
    return db_debit

def get_debit_notes(db: Session, skip: int = 0):
    db_debits = db.query(DebitNote).options(joinedload(DebitNote.items)).offset(skip).all()
    response_debits = []
    for db_debit in db_debits:
        response_items = [DebitNoteItemResponse(
            sno=item.sno,
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            amount=item.amount
        ) for item in db_debit.items]
        response_debit = DebitNoteResponse(
            id=db_debit.id,
            debit_note_number=db_debit.debit_note_number,
            date=db_debit.date,
            original_po_number=db_debit.original_po_number,
            original_invoice_date=db_debit.original_invoice_date,
            supplier_name=db_debit.supplier_name,
            reason_for_issue=db_debit.reason_for_issue,
            total_amount=db_debit.total_amount,
            gst=db_debit.gst,
            total_credit=db_debit.total_credit,
            remarks=db_debit.remarks,
            authorised_signatory=db_debit.authorised_signatory,
            status=db_debit.status,
            items=response_items
        )
        response_debits.append(response_debit)
    return DebitNoteList(debit_notes=response_debits, total_count=len(response_debits))

def get_debit_note(db: Session, debit_id: int):
    db_debit = db.query(DebitNote).options(joinedload(DebitNote.items)).filter(DebitNote.id == debit_id).first()
    if not db_debit:
        raise HTTPException(status_code=404, detail="Debit note not found")
    
    response_items = [DebitNoteItemResponse(
        sno=item.sno,
        description=item.description,
        quantity=item.quantity,
        unit_price=item.unit_price,
        amount=item.amount
    ) for item in db_debit.items]
    
    return DebitNoteResponse(
        id=db_debit.id,
        debit_note_number=db_debit.debit_note_number,
        date=db_debit.date,
        original_po_number=db_debit.original_po_number,
        original_invoice_date=db_debit.original_invoice_date,
        supplier_name=db_debit.supplier_name,
        reason_for_issue=db_debit.reason_for_issue,
        total_amount=db_debit.total_amount,
        gst=db_debit.gst,
        total_credit=db_debit.total_credit,
        remarks=db_debit.remarks,
        authorised_signatory=db_debit.authorised_signatory,
        status=db_debit.status,
        items=response_items
    )

def update_debit_note(db: Session, debit_id: int, update_data: dict):
    db_debit = db.query(DebitNote).filter(DebitNote.id == debit_id).first()
    if not db_debit:
        raise HTTPException(status_code=404, detail="Debit note not found")
    
    for field, value in update_data.items():
        setattr(db_debit, field, value)
    
    db_debit.total_amount = sum(item.amount for item in db_debit.items)
    db_debit.total_credit = db_debit.total_amount + db_debit.gst
    
    db.commit()
    db.refresh(db_debit)
    return db_debit

def delete_debit_note(db: Session, debit_id: int):
    db_debit = db.query(DebitNote).filter(DebitNote.id == debit_id).first()
    if not db_debit:
        raise HTTPException(status_code=404, detail="Debit note not found")
    
    db.delete(db_debit)
    db.commit()
    return {"message": "Debit note deleted successfully"}

# ✅ SALES ORDER CRUD
def create_sales_order(db: Session, sales_data: dict):
    so_number = sales_data.get("so_number")
    if not so_number or db.query(SalesOrder).filter(SalesOrder.so_number == so_number).first():
        raise HTTPException(status_code=400, detail="SO number must be unique and provided")
    
    customer_name = sales_data.get("customer_name")
    customer = None
    if customer_name:
        customer = db.query(Customer).filter(Customer.customer_name == customer_name).first()
        if not customer:
            customer = Customer(customer_name=customer_name)
            db.add(customer)
            db.commit()
            db.refresh(customer)
    
    expected_delivery_date_str = sales_data.get("expected_delivery_date")
    expected_delivery_date = None
    if expected_delivery_date_str:
        try:
            if isinstance(expected_delivery_date_str, str):
                date_str = expected_delivery_date_str.replace('Z', '+00:00')
                expected_delivery_date = datetime.fromisoformat(date_str)
            else:
                expected_delivery_date = datetime.fromisoformat(expected_delivery_date_str.isoformat())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid expected_delivery_date format: {e}")
    
    subtotal = 0
    total_discount = 0
    total_tax = 0
    items = sales_data.get("items", [])
    for item_data in items:
        item_subtotal = item_data.get("quantity", 0) * item_data.get("unit_price", 0)
        item_discount = item_subtotal * (item_data.get("discount", 0) / 100) if item_data.get("discount") else 0
        item_tax = item_subtotal * (item_data.get("tax", 0) / 100) if item_data.get("tax") else 0
        subtotal += item_subtotal
        total_discount += item_discount
        total_tax += item_tax
    
    grand_total = subtotal - total_discount + total_tax + sales_data.get("delivery_charges", 0)
    
    db_sales = SalesOrder(
        so_number=so_number,
        customer_id=customer.id if customer else None,
        customer_name=customer_name,
        billing_address=sales_data.get("billing_address"),
        shipping_address=sales_data.get("shipping_address"),
        customer_gstin=sales_data.get("customer_gstin"),
        salesperson=sales_data.get("salesperson"),
        payment_terms=sales_data.get("payment_terms"),
        expected_delivery_date=expected_delivery_date,
        subtotal=subtotal,
        discount=total_discount,
        tax=total_tax,
        delivery_charges=sales_data.get("delivery_charges", 0),
        grand_total=grand_total,
        terms_and_conditions=sales_data.get("terms_and_conditions", ""),
        status="PENDING"
    )
    db.add(db_sales)
    db.commit()
    db.refresh(db_sales)
    
    for idx, item_data in enumerate(items, 1):
        item_subtotal = item_data.get("quantity", 0) * item_data.get("unit_price", 0)
        item_discount = item_subtotal * (item_data.get("discount", 0) / 100) if item_data.get("discount") else 0
        item_tax = item_subtotal * (item_data.get("tax", 0) / 100) if item_data.get("tax") else 0
        item_total = item_subtotal - item_discount + item_tax
        
        db_item = SalesOrderItem(
            sales_order_id=db_sales.id,
            sno=idx,
            description=item_data.get("description"),
            quantity=item_data.get("quantity", 0),
            unit=item_data.get("unit", ""),
            unit_price=item_data.get("unit_price", 0),
            discount=item_data.get("discount", 0),
            tax=item_data.get("tax", 0),
            total=item_total
        )
        db.add(db_item)
    
    db.commit()
    return db_sales

def get_sales_orders(db: Session, skip: int = 0):
    db_orders = db.query(SalesOrder).options(joinedload(SalesOrder.items)).offset(skip).all()
    response_orders = []
    for db_order in db_orders:
        response_items = [SalesOrderItemResponse(
            sno=item.sno,
            description=item.description,
            quantity=item.quantity,
            unit=item.unit,
            unit_price=item.unit_price,
            discount=item.discount,
            tax=item.tax,
            total=item.total
        ) for item in db_order.items]
        response_order = SalesOrderResponse(
            id=db_order.id,
            so_number=db_order.so_number,
            date=db_order.date,
            customer_name=db_order.customer_name,
            billing_address=db_order.billing_address,
            shipping_address=db_order.shipping_address,
            customer_gstin=db_order.customer_gstin,
            salesperson=db_order.salesperson,
            payment_terms=db_order.payment_terms,
            expected_delivery_date=db_order.expected_delivery_date,
            subtotal=db_order.subtotal,
            discount=db_order.discount,
            tax=db_order.tax,
            delivery_charges=db_order.delivery_charges,
            grand_total=db_order.grand_total,
            terms_and_conditions=db_order.terms_and_conditions,
            status=db_order.status,
            items=response_items
        )
        response_orders.append(response_order)
    return SalesOrderList(sales_orders=response_orders, total_count=len(response_orders))

def get_sales_order(db: Session, order_id: int):
    db_order = db.query(SalesOrder).options(joinedload(SalesOrder.items)).filter(SalesOrder.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Sales order not found")
    
    response_items = [SalesOrderItemResponse(
        sno=item.sno,
        description=item.description,
        quantity=item.quantity,
        unit=item.unit,
        unit_price=item.unit_price,
        discount=item.discount,
        tax=item.tax,
        total=item.total
    ) for item in db_order.items]
    
    return SalesOrderResponse(
        id=db_order.id,
        so_number=db_order.so_number,
        date=db_order.date,
        customer_name=db_order.customer_name,
        billing_address=db_order.billing_address,
        shipping_address=db_order.shipping_address,
        customer_gstin=db_order.customer_gstin,
        salesperson=db_order.salesperson,
        payment_terms=db_order.payment_terms,
        expected_delivery_date=db_order.expected_delivery_date,
        subtotal=db_order.subtotal,
        discount=db_order.discount,
        tax=db_order.tax,
        delivery_charges=db_order.delivery_charges,
        grand_total=db_order.grand_total,
        terms_and_conditions=db_order.terms_and_conditions,
        status=db_order.status,
        items=response_items
    )

def update_sales_order(db: Session, order_id: int, update_data: dict):
    db_order = db.query(SalesOrder).filter(SalesOrder.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Sales order not found")
    
    for field, value in update_data.items():
        setattr(db_order, field, value)
    
    db_order.subtotal = sum(item.total for item in db_order.items)
    db_order.grand_total = db_order.subtotal - db_order.discount + db_order.tax + db_order.delivery_charges
    
    db.commit()
    db.refresh(db_order)
    return db_order

def delete_sales_order(db: Session, order_id: int):
    db_order = db.query(SalesOrder).filter(SalesOrder.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Sales order not found")
    
    db.delete(db_order)
    db.commit()
    return {"message": "Sales order deleted successfully"}

# ✅ SALES RETURN CRUD
def create_sales_return(db: Session, return_data: dict):
    reference = return_data.get("reference")
    if not reference or db.query(SalesReturn).filter(SalesReturn.reference == reference).first():
        raise HTTPException(status_code=400, detail="Reference must be unique and provided")
    
    customer_name = return_data.get("customer_name")
    customer = None
    if customer_name:
        customer = db.query(Customer).filter(Customer.customer_name == customer_name).first()
        if not customer:
            customer = Customer(customer_name=customer_name)
            db.add(customer)
            db.commit()
            db.refresh(customer)
    
    date_str = return_data.get("date")
    return_date = datetime.utcnow()
    if date_str:
        try:
            if isinstance(date_str, str):
                date_str = date_str.replace('Z', '+00:00')
                return_date = datetime.fromisoformat(date_str)
            else:
                return_date = datetime.fromisoformat(date_str.isoformat())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid date format: {e}")
    
    subtotal = 0
    items = return_data.get("items", [])
    for item_data in items:
        item_total = item_data.get("quantity", 0) * item_data.get("cost", 0)
        subtotal += item_total
    
    total = subtotal + return_data.get("order_tax", 0) - return_data.get("order_discount", 0) + return_data.get("shipping", 0)
    due = total
    
    db_return = SalesReturn(
        reference=reference,
        date=return_date,
        customer_id=customer.id if customer else None,
        customer_name=customer_name,
        order_tax=return_data.get("order_tax", 0),
        order_discount=return_data.get("order_discount", 0),
        shipping=return_data.get("shipping", 0),
        total=total,
        paid=0,
        due=due,
        payment_status="UNPAID",
        status=return_data.get("status", "PENDING"),
        description=return_data.get("description", "")
    )
    db.add(db_return)
    db.commit()
    db.refresh(db_return)
    
    for item_data in items:
        description = item_data.get("description")
        product = db.query(Product).filter(Product.product_name.ilike(f"%{description}%")).first()
        
        db_item = SalesReturnItem(
            sales_return_id=db_return.id,
            description=description,
            quantity=item_data.get("quantity", 0),
            cost=item_data.get("cost", 0),
            total_cost=item_data.get("quantity", 0) * item_data.get("cost", 0)
        )
        db.add(db_item)
        
        if product:
            if product.quantity < item_data.get("quantity", 0):
                raise HTTPException(status_code=400, detail=f"Insufficient stock for {description}")
            product.quantity -= item_data.get("quantity", 0)
            db.commit()
    
    db.commit()
    return db_return

def get_sales_returns(db: Session, skip: int = 0) -> Dict[str, Any]:
    """
    Retrieve sales returns from the database with pagination support.
    
    Args:
        db (Session): SQLAlchemy database session
        skip (int): Number of records to skip (default: 0)
    
    Returns:
        Dict[str, Any]: Dictionary with 'sales_returns' (list of return dicts) and 'total_count' (int)
    """
    # Query all sales returns with joined items (no limit for total_count accuracy)
    # Note: For production, consider adding .limit() if dataset is large
    db_returns = (
        db.query(SalesReturn)
        .options(joinedload(SalesReturn.items))
        .offset(skip)
        .all()
    )
    
    response_returns: List[Dict[str, Any]] = []
    for db_return in db_returns:
        # Safely extract first product description
        first_product = db_return.items[0].description if db_return.items else "N/A"
        
        response_returns.append({
            "id": db_return.id,
            "product": first_product,
            "date": db_return.date.isoformat() if db_return.date else None,  # Convert date to string
            "customer": db_return.customer_name or "N/A",
            "status": db_return.status or "N/A",
            "total": float(db_return.total) if db_return.total else 0.0,
            "paid": float(db_return.paid) if db_return.paid else 0.0,
            "due": float(db_return.due) if db_return.due else 0.0,
            "payment_status": db_return.payment_status or "N/A"
        })
    
    return {
        "sales_returns": response_returns,
        "total_count": len(response_returns)
    }

def get_sales_return(db: Session, return_id: int):
    db_return = db.query(SalesReturn).options(joinedload(SalesReturn.items)).filter(SalesReturn.id == return_id).first()
    if not db_return:
        raise HTTPException(status_code=404, detail="Sales return not found")
    
    response_items = [SalesReturnItemResponse(
        description=item.description,
        quantity=item.quantity,
        cost=item.cost,
        total_cost=item.total_cost
    ) for item in db_return.items]
    
    return SalesReturnResponse(
        id=db_return.id,
        reference=db_return.reference,
        date=db_return.date,
        customer_name=db_return.customer_name,
        order_tax=db_return.order_tax,
        order_discount=db_return.order_discount,
        shipping=db_return.shipping,
        total=db_return.total,
        paid=db_return.paid,
        due=db_return.due,
        payment_status=db_return.payment_status,
        status=db_return.status,
        description=db_return.description,
        items=response_items
    )

def update_sales_return(db: Session, return_id: int, update_data: dict):
    db_return = db.query(SalesReturn).filter(SalesReturn.id == return_id).first()
    if not db_return:
        raise HTTPException(status_code=404, detail="Sales return not found")
    
    for field, value in update_data.items():
        setattr(db_return, field, value)
    
    db_return.total = sum(item.total_cost for item in db_return.items) + db_return.order_tax - db_return.order_discount + db_return.shipping
    db_return.due = db_return.total - db_return.paid
    
    db.commit()
    db.refresh(db_return)
    return db_return

def delete_sales_return(db: Session, return_id: int):
    db_return = db.query(SalesReturn).filter(SalesReturn.id == return_id).first()
    if not db_return:
        raise HTTPException(status_code=404, detail="Sales return not found")
    
    db.delete(db_return)
    db.commit()
    return {"message": "Sales return deleted successfully"}

# ✅ CREDIT NOTE CRUD
def create_credit_note(db: Session, credit_data: dict):
    credit_note_number = credit_data.get("credit_note_number")
    if not credit_note_number or db.query(CreditNote).filter(CreditNote.credit_note_number == credit_note_number).first():
        raise HTTPException(status_code=400, detail="Credit note number must be unique and provided")
    
    customer_name = credit_data.get("customer_name")
    customer = None
    if customer_name:
        customer = db.query(Customer).filter(Customer.customer_name == customer_name).first()
        if not customer:
            customer = Customer(customer_name=customer_name)
            db.add(customer)
            db.commit()
            db.refresh(customer)
    
    original_invoice_date_str = credit_data.get("original_invoice_date")
    original_invoice_date = None
    if original_invoice_date_str:
        try:
            if isinstance(original_invoice_date_str, str):
                date_str = original_invoice_date_str.replace('Z', '+00:00')
                original_invoice_date = datetime.fromisoformat(date_str)
            else:
                original_invoice_date = datetime.fromisoformat(original_invoice_date_str.isoformat())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid original_invoice_date format: {e}")
    
    total_amount = 0
    items = credit_data.get("items", [])
    for item_data in items:
        item_total = item_data.get("quantity", 0) * item_data.get("unit_price", 0)
        total_amount += item_total
    
    total_credit = total_amount + credit_data.get("gst", 0)
    
    db_credit = CreditNote(
        credit_note_number=credit_note_number,
        original_po_number=credit_data.get("original_po_number"),
        original_invoice_date=original_invoice_date,
        customer_id=customer.id if customer else None,
        customer_name=customer_name,
        reason_for_issue=credit_data.get("reason_for_issue"),
        total_amount=total_amount,
        gst=credit_data.get("gst", 0),
        total_credit=total_credit,
        remarks=credit_data.get("remarks", ""),
        authorised_signatory=credit_data.get("authorised_signatory", ""),
        status=credit_data.get("status", "PENDING")
    )
    db.add(db_credit)
    db.commit()
    db.refresh(db_credit)
    
    for idx, item_data in enumerate(items, 1):
        db_item = CreditNoteItem(
            credit_note_id=db_credit.id,
            sno=idx,
            description=item_data.get("description"),
            quantity=item_data.get("quantity", 0),
            unit_price=item_data.get("unit_price", 0),
            amount=item_data.get("quantity", 0) * item_data.get("unit_price", 0)
        )
        db.add(db_item)
    
    db.commit()
    return db_credit

def get_credit_notes(db: Session, skip: int = 0):
    db_credits = db.query(CreditNote).options(joinedload(CreditNote.items)).offset(skip).all()
    response_credits = []
    for db_credit in db_credits:
        response_items = [CreditNoteItemResponse(
            sno=item.sno,
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            amount=item.amount
        ) for item in db_credit.items]
        response_credit = CreditNoteResponse(
            id=db_credit.id,
            credit_note_number=db_credit.credit_note_number,
            date=db_credit.date,
            original_po_number=db_credit.original_po_number,
            original_invoice_date=db_credit.original_invoice_date,
            customer_name=db_credit.customer_name,
            reason_for_issue=db_credit.reason_for_issue,
            total_amount=db_credit.total_amount,
            gst=db_credit.gst,
            total_credit=db_credit.total_credit,
            remarks=db_credit.remarks,
            authorised_signatory=db_credit.authorised_signatory,
            status=db_credit.status,
            items=response_items
        )
        response_credits.append(response_credit)
    return CreditNoteList(credit_notes=response_credits, total_count=len(response_credits))

def get_credit_note(db: Session, credit_id: int):
    db_credit = db.query(CreditNote).options(joinedload(CreditNote.items)).filter(CreditNote.id == credit_id).first()
    if not db_credit:
        raise HTTPException(status_code=404, detail="Credit note not found")
    
    response_items = [CreditNoteItemResponse(
        sno=item.sno,
        description=item.description,
        quantity=item.quantity,
        unit_price=item.unit_price,
        amount=item.amount
    ) for item in db_credit.items]
    
    return CreditNoteResponse(
        id=db_credit.id,
        credit_note_number=db_credit.credit_note_number,
        date=db_credit.date,
        original_po_number=db_credit.original_po_number,
        original_invoice_date=db_credit.original_invoice_date,
        customer_name=db_credit.customer_name,
        reason_for_issue=db_credit.reason_for_issue,
        total_amount=db_credit.total_amount,
        gst=db_credit.gst,
        total_credit=db_credit.total_credit,
        remarks=db_credit.remarks,
        authorised_signatory=db_credit.authorised_signatory,
        status=db_credit.status,
        items=response_items
    )

def update_credit_note(db: Session, credit_id: int, update_data: dict):
    db_credit = db.query(CreditNote).filter(CreditNote.id == credit_id).first()
    if not db_credit:
        raise HTTPException(status_code=404, detail="Credit note not found")
    
    for field, value in update_data.items():
        setattr(db_credit, field, value)
    
    db_credit.total_amount = sum(item.amount for item in db_credit.items)
    db_credit.total_credit = db_credit.total_amount + db_credit.gst
    
    db.commit()
    db.refresh(db_credit)
    return db_credit

def delete_credit_note(db: Session, credit_id: int):
    db_credit = db.query(CreditNote).filter(CreditNote.id == credit_id).first()
    if not db_credit:
        raise HTTPException(status_code=404, detail="Credit note not found")
    
    db.delete(db_credit)
    db.commit()
    return {"message": "Credit note deleted successfully"}

def generate_customer_code(db: Session) -> str:
    # Generate unique code like CU001 - Fixed for SQLite (SUBSTR instead of SUBSTRING)
    result = db.execute(text("SELECT COALESCE(MAX(CAST(SUBSTR(code, 3) AS INTEGER)), 0) + 1 FROM customers WHERE code LIKE 'CU%'"))
    next_num = result.scalar()
    return f"CU{next_num:03d}"

def get_customers(db: Session, skip: int = 0, limit: int = 100) -> List[CustomerListItem]:
    customers = db.query(Customer).offset(skip).limit(limit).all()
    return [CustomerListItem.model_validate({
        "code": c.code,
        "customer": f"{c.first_name or ''} {c.last_name or ''}".strip() or "N/A",
        "email": c.email,
        "phone": c.phone,
        "country": c.country,
        "status": c.status or "Inactive"
    }) for c in customers]

def get_customer(db: Session, customer_id: int):
    return db.query(Customer).filter(Customer.id == customer_id).first()

def create_customer(db: Session, customer: CustomerCreate, upload_dir: str = "uploads/customers"):
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
    
    code = generate_customer_code(db)
    db_customer = models.Customer(
        code=code,
        first_name=customer.first_name,
        last_name=customer.last_name,
        customer_name=f"{customer.first_name} {customer.last_name}",  # Add this line
        email=customer.email,
        phone=customer.phone,
        address=customer.address,
        city=customer.city,
        state=customer.state,
        country=customer.country,
        postal_code=customer.postal_code,
        status=customer.status
    )
    db.add(db_customer)
    db.commit()
    db.refresh(db_customer)

    # Handle image upload if provided
    if customer.image:
        file_extension = customer.image.filename.split(".")[-1]
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"{db_customer.id}_{timestamp}.{file_extension}"
        image_path = os.path.join(upload_dir, filename)
        with open(image_path, "wb") as buffer:
            buffer.write(customer.image.file.read())
        db_customer.image_path = image_path
        db.commit()
        db.refresh(db_customer)

    return db_customer

def delete_customer(db: Session, customer_id: int):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if customer:
        # Optionally delete image file
        if customer.image_path and os.path.exists(customer.image_path):
            os.remove(customer.image_path)
        db.delete(customer)
        db.commit()
        return customer
    return None

def update_customer(db: Session, customer_id: int, customer_update: CustomerUpdate):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if customer:
        update_data = customer_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(customer, field, value)
        db.commit()
        db.refresh(customer)
        return customer
    return None

def generate_supplier_code(db: Session) -> str:
    # Generate unique code like SU001
    result = db.execute(text("SELECT COALESCE(MAX(CAST(SUBSTR(code, 3) AS INTEGER)), 0) + 1 FROM suppliers WHERE code LIKE 'SU%'"))
    next_num = result.scalar()
    return f"SU{next_num:03d}"

def get_suppliers(db: Session) -> List[SupplierListItem]:
    suppliers = db.query(Supplier).all()
    return [SupplierListItem.model_validate({
        "code": s.code or "N/A",
        "supplier": s.supplier_name or f"{s.first_name or ''} {s.last_name or ''}".strip() or "N/A",
        "email": s.email or "N/A",
        "phone": s.phone or "N/A",
        "country": s.country or "N/A",
        "status": s.status or "Inactive"
    }) for s in suppliers]

def get_supplier(db: Session, supplier_id: int):
    return db.query(Supplier).filter(Supplier.id == supplier_id).first()

def create_supplier(db: Session, supplier: SupplierCreate, upload_dir: str = "uploads/suppliers"):
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
    
    # Check for duplicate email
    existing = db.query(Supplier).filter(Supplier.email == supplier.email).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Supplier with email '{supplier.email}' already exists")
    
    code = generate_supplier_code(db)
    supplier_name = f"{supplier.first_name} {supplier.last_name}"
    db_supplier = Supplier(
        code=code,
        first_name=supplier.first_name,
        last_name=supplier.last_name,
        supplier_name=supplier_name,
        email=supplier.email,
        phone=supplier.phone,
        address=supplier.address,
        city=supplier.city,
        state=supplier.state,
        country=supplier.country,
        postal_code=supplier.postal_code,
        status=supplier.status
    )
    db.add(db_supplier)
    db.commit()
    db.refresh(db_supplier)

    # Handle image upload if provided
    if supplier.image:
        file_extension = supplier.image.filename.split(".")[-1]
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"{db_supplier.id}_{timestamp}.{file_extension}"
        image_path = os.path.join(upload_dir, filename)
        with open(image_path, "wb") as buffer:
            buffer.write(supplier.image.file.read())
        db_supplier.image_path = image_path
        db.commit()
        db.refresh(db_supplier)

    return db_supplier

def delete_supplier(db: Session, supplier_id: int):
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if supplier:
        # Optionally delete image file
        if supplier.image_path and os.path.exists(supplier.image_path):
            os.remove(supplier.image_path)
        db.delete(supplier)
        db.commit()
        return supplier
    return None

def update_supplier(db: Session, supplier_id: int, supplier_update: SupplierUpdate):
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if supplier:
        update_data = supplier_update.model_dump(exclude_unset=True)
        if "first_name" in update_data and "last_name" in update_data:
            supplier.supplier_name = f"{update_data['first_name']} {update_data['last_name']}"
        for field, value in update_data.items():
            setattr(supplier, field, value)
        db.commit()
        db.refresh(supplier)
        return supplier
    return None

def get_warehouses(db: Session) -> List[WarehouseListItem]:
    # Fetch warehouses first
    warehouses = db.query(Warehouse).all()
    
    # For each warehouse, calculate aggregates with separate subqueries (avoids join ambiguity)
    for w in warehouses:
        # Total products: count products where warehouse name matches
        total_products = db.query(func.count(Product.id)).filter(Product.warehouse == w.name).scalar() or 0
        
        # Stock: sum stock transactions quantity for matching products
        stock = db.query(func.sum(StockTransaction.quantity)).join(Product).filter(Product.warehouse == w.name).scalar() or 0
        
        # Qty: sum product quantities for matching warehouse
        qty = db.query(func.sum(Product.quantity)).filter(Product.warehouse == w.name).scalar() or 0
        
        # Temporarily attach for mapping
        w._total_products = total_products
        w._stock = stock
        w._qty = qty
    
    # Map to schema
    return [WarehouseListItem.model_validate({
        "name": w.name,
        "contact_person": w.contact_person,
        "phone": w.phone,
        "total_products": getattr(w, '_total_products', 0),
        "stock": getattr(w, '_stock', 0),
        "qty": getattr(w, '_qty', 0),
        "created_on": w.created_on,
        "status": w.status or "Active"
    }) for w in warehouses]

def get_warehouse(db: Session, warehouse_id: int):
    return db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()

def create_warehouse(db: Session, warehouse: WarehouseCreate):
    db_warehouse = Warehouse(**warehouse.model_dump())
    db.add(db_warehouse)
    db.commit()
    db.refresh(db_warehouse)
    return db_warehouse

def delete_warehouse(db: Session, warehouse_id: int):
    warehouse = db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
    if warehouse:
        db.delete(warehouse)
        db.commit()
        return warehouse
    return None

def update_warehouse(db: Session, warehouse_id: int, warehouse_update: WarehouseUpdate):
    warehouse = db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
    if warehouse:
        update_data = warehouse_update.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(warehouse, field, value)
        db.commit()
        db.refresh(warehouse)
        return warehouse
    return None

if __name__ == "__main__" and __package__ is None:
    # Direct run (e.g., python crud.py): Add current dir to path, use absolute import
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from models import Product
    print("Running directly: Using absolute import")
else:
    # Package/module run (e.g., python -m ims_backend.crud): Use relative
    print("Running as package: Using relative import")