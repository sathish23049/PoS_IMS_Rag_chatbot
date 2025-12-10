from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, WebSocket,APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import io
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.units import inch
import pandas as pd
from datetime import date
from pydantic import BaseModel
import os
import crud
import schemas
import json
# New import for AI agent
import ai_agent
from database import engine


# Create uploads directory if it doesn't exist
os.makedirs("uploads", exist_ok=True)
os.makedirs("uploads/customers", exist_ok=True)  # For customer images

# Import CRUD functions
from crud import (
    create_product, get_product, get_expired_products, get_low_stock_products,
    create_category, get_categories, get_category,
    create_stock_transaction, get_stock_transactions, get_stock_transaction,
    update_stock_transaction, delete_stock_transaction,
    create_stock_adjustment, get_stock_adjustments, get_stock_adjustment,
    update_stock_adjustment, delete_stock_adjustment,
    create_stock_transfer, get_stock_transfers, get_stock_transfer,
    update_stock_transfer_status, delete_stock_transfer, bulk_import_transfers,
    create_purchase, get_purchases, update_purchase_payment,
    create_purchase_order, get_purchase_orders, get_purchase_order,
    update_purchase_order_status, delete_purchase_order,
    create_purchase_return, get_purchase_returns, update_purchase_return_payment,
    create_purchase_item, get_purchase_items,
    get_purchase_by_id, get_purchase_return_by_id, create_debit_note, update_debit_note,
    get_debit_notes, delete_debit_note, get_debit_note, get_credit_notes,
    create_sales_order, get_sales_order, get_sales_orders, update_sales_order,
    delete_sales_order, create_sales_return, get_sales_returns, get_sales_return,
    update_sales_return, delete_sales_return, create_credit_note, update_credit_note,
    get_credit_note, delete_credit_note,
    get_customers, create_customer, delete_customer, update_customer,create_product,ProductCreate
)

# Import schemas
from schemas import (
    ProductCreate, ProductResponse, ExpiredProductList, LowStockList,
    CategoryCreate, CategoryResponse, CategoryList,
    StockCreate, StockUpdate, StockResponse, StockList,
    StockAdjustmentCreate, StockAdjustmentUpdate, StockAdjustmentResponse, StockAdjustmentList,
    StockTransferCreate, StockTransferResponse, StockTransferList,
    StockTransferBulkImport,
    PurchaseCreate, PurchaseResponse, PurchaseList,
    PurchaseItemCreate, PurchaseItemResponse,
    PurchaseOrderCreate, PurchaseOrderResponse, PurchaseOrderList,
    PurchaseReturnCreate, PurchaseReturnResponse, PurchaseReturnList,
    DebitNoteCreate, DebitNoteResponse, DebitNoteList,
    SalesOrderCreate, SalesOrderResponse, SalesOrderList,
    SalesReturnCreate, SalesReturnResponse, SalesReturnList,
    CreditNoteCreate, CreditNoteResponse, CreditNoteList,
    CustomerCreate, CustomerResponse, CustomerListItem, CustomerUpdate
)

# Import models and database
from models import Base, Product, Purchase, PurchaseReturn, DebitNote, DebitNoteItem, Supplier
from database import engine, get_db

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="POS Complete API", description="Full POS System Backend")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for images
app.mount("/static", StaticFiles(directory="uploads"), name="static")

class SalesReturnList(BaseModel):
    sales_returns: List[Dict[str, Any]]
    total_count: int

# Products endpoints
@app.post("/products", response_model=dict, status_code=201, tags=["Products"])
async def create_product_api(product: ProductCreate, db: Session = Depends(get_db)):
    # Fixed: Use obj_in to match CRUD signature
    db_product = create_product(db=db, obj_in=product)
    if not db_product:
        raise HTTPException(status_code=400, detail="Product creation failed")
    return {"message": "Product created successfully", "id": db_product.id}

router = APIRouter(  # Instantiate the router
    prefix="/api",  # Optional: Groups routes under /api
    tags=["products"],  # Optional: For docs grouping
)

@router.post("/products")
def create_new_product(product: ProductCreate):
    try:
        new_product = create_product(db=db, obj_in=product)
        return {"id": new_product.id, "status": "created"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal error")

@app.get("/products/{product_id}", response_model=ProductResponse, tags=["Products"])
async def get_product_api(product_id: int, db: Session = Depends(get_db)):
    db_product = get_product(db=db, product_id=product_id)
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return db_product

@app.get("/products", response_model=List[ProductResponse], tags=["Products"])
async def list_products(db: Session = Depends(get_db)):
    products = db.query(Product).all()
    return [ProductResponse.model_validate(p) for p in products]

@app.get("/expired-products", response_model=ExpiredProductList, tags=["Expired Products"])
async def get_expired_products_api(db: Session = Depends(get_db)):
    expired_list = get_expired_products(db=db)
    return ExpiredProductList(
        expired_products=expired_list,
        total_count=len(expired_list),
        today_date=date.today()
    )

@app.get("/expired-products/pdf", tags=["Expired Products"])
async def download_expired_products_pdf(db: Session = Depends(get_db)):
    expired_list = get_expired_products(db=db)
    
    if not expired_list:
        raise HTTPException(status_code=404, detail="No expired products found")
    
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    
    title = Paragraph("Expired Products Report", styles['Title'])
    date_para = Paragraph(f"Generated on: {date.today()}", styles['Normal'])
    
    data = [["SKU", "Product Name", "Manufactured Date", "Expiry Date"]]
    for item in expired_list:
        data.append([
            item.sku,
            item.product_name,
            str(item.manufactured_date),
            str(item.expiry_on)
        ])
    
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    story = [title, Spacer(1, 0.2*inch), date_para, Spacer(1, 0.3*inch), table]
    doc.build(story)
    
    buffer.seek(0)
    return StreamingResponse(
        buffer, 
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=expired_products_{date.today()}.pdf"}
    )

@app.get("/expired-products/excel", tags=["Expired Products"])
async def download_expired_products_excel(db: Session = Depends(get_db)):
    expired_list = get_expired_products(db=db)
    
    if not expired_list:
        raise HTTPException(status_code=404, detail="No expired products found")
    
    df = pd.DataFrame([
        {
            "SKU": item.sku,
            "Product Name": item.product_name,
            "Manufactured Date": str(item.manufactured_date),
            "Expiry Date": str(item.expiry_on)
        }
        for item in expired_list
    ])
    
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Expired Products', index=False)
    
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=expired_products_{date.today()}.xlsx"}
    )

@app.get("/low-stock", response_model=LowStockList, tags=["Low Stock"])
async def get_low_stock_api(db: Session = Depends(get_db)):
    low_stock_list = get_low_stock_products(db=db)
    return LowStockList(
        low_stock_products=low_stock_list,
        total_count=len(low_stock_list),
        today_date=date.today()
    )

@app.get("/low-stock/pdf", tags=["Low Stock"])
async def download_low_stock_pdf(db: Session = Depends(get_db)):
    low_stock_list = get_low_stock_products(db=db)
    
    if not low_stock_list:
        raise HTTPException(status_code=404, detail="No low stock products found")
    
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    
    title = Paragraph("Low Stock Alert Report", styles['Title'])
    date_para = Paragraph(f"Generated on: {date.today()}", styles['Normal'])
    
    data = [["Warehouse", "Store", "Product", "Category", "SKU", "Qty", "Alert", "Shortage"]]
    for item in low_stock_list:
        data.append([
            item.warehouse,
            item.store,
            item.product_name,
            item.category,
            item.sku,
            str(item.quantity),
            str(item.quantity_alert),
            str(item.shortage)
        ])
    
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    story = [title, Spacer(1, 0.2*inch), date_para, Spacer(1, 0.3*inch), table]
    doc.build(story)
    
    buffer.seek(0)
    return StreamingResponse(
        buffer, 
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=low_stock_{date.today()}.pdf"}
    )

@app.get("/low-stock/excel", tags=["Low Stock"])
async def download_low_stock_excel(db: Session = Depends(get_db)):
    low_stock_list = get_low_stock_products(db=db)
    
    if not low_stock_list:
        raise HTTPException(status_code=404, detail="No low stock products found")
    
    df = pd.DataFrame([
        {
            "Warehouse": item.warehouse,
            "Store": item.store,
            "Product Name": item.product_name,
            "Category": item.category,
            "SKU": item.sku,
            "Current Qty": item.quantity,
            "Qty Alert": item.quantity_alert,
            "Shortage": item.shortage
        }
        for item in low_stock_list
    ])
    
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Low Stock Alert', index=False)
    
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=low_stock_{date.today()}.xlsx"}
    )

# Categories endpoints
@app.post("/categories", response_model=dict, status_code=201, tags=["Categories"])
async def create_category_api(category: CategoryCreate, db: Session = Depends(get_db)):
    db_category = create_category(db=db, category=category)
    return {"message": "Category created successfully", "id": db_category.id}

@app.get("/categories", response_model=CategoryList, tags=["Categories"])
async def list_categories(db: Session = Depends(get_db), skip: int = 0):
    categories_list = get_categories(db=db, skip=skip)
    return CategoryList(
        categories=categories_list,
        total_count=len(categories_list)
    )

@app.get("/categories/{category_id}", response_model=CategoryResponse, tags=["Categories"])
async def get_category_api(category_id: int, db: Session = Depends(get_db)):
    db_category = get_category(db=db, category_id=category_id)
    if db_category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return db_category

# Stock Management endpoints
@app.post("/stocks", response_model=dict, status_code=201, tags=["Stock Management"])
async def create_stock_api(stock: StockCreate, db: Session = Depends(get_db)):
    db_stock = create_stock_transaction(db=db, stock=stock)
    return {"message": "Stock added successfully", "id": db_stock.id, "quantity": stock.quantity}

@app.get("/stocks", response_model=StockList, tags=["Stock Management"])
async def list_stocks(db: Session = Depends(get_db), skip: int = 0):
    stocks_list = get_stock_transactions(db=db, skip=skip)
    return StockList(stocks=stocks_list, total_count=len(stocks_list))

@app.get("/stocks/{stock_id}", response_model=StockResponse, tags=["Stock Management"])
async def get_stock_api(stock_id: int, db: Session = Depends(get_db)):
    db_stock = get_stock_transaction(db=db, stock_id=stock_id)
    if not db_stock:
        raise HTTPException(status_code=404, detail="Stock not found")
    return db_stock

@app.put("/stocks/{stock_id}", response_model=StockResponse, tags=["Stock Management"])
async def update_stock_api(stock_id: int, stock_update: StockUpdate, db: Session = Depends(get_db)):
    updated_stock = update_stock_transaction(db=db, stock_id=stock_id, stock_update=stock_update)
    return updated_stock

@app.delete("/stocks/{stock_id}", response_model=dict, tags=["Stock Management"])
async def delete_stock_api(stock_id: int, db: Session = Depends(get_db)):
    result = delete_stock_transaction(db=db, stock_id=stock_id)
    return result

# Stock Adjustments endpoints
@app.post("/stock-adjustments", response_model=dict, status_code=201, tags=["Stock Adjustments"])
async def create_adjustment_api(adjustment: StockAdjustmentCreate, db: Session = Depends(get_db)):
    db_adjustment = create_stock_adjustment(db=db, adjustment=adjustment)
    return {
        "message": "Stock adjusted successfully", 
        "id": db_adjustment.id, 
        "quantity": adjustment.quantity
    }

@app.get("/stock-adjustments", response_model=StockAdjustmentList, tags=["Stock Adjustments"])
async def list_adjustments(db: Session = Depends(get_db), skip: int = 0):
    adjustments_list = get_stock_adjustments(db=db, skip=skip)
    return StockAdjustmentList(adjustments=adjustments_list, total_count=len(adjustments_list))

@app.get("/stock-adjustments/{adjustment_id}", response_model=StockAdjustmentResponse, tags=["Stock Adjustments"])
async def get_adjustment_api(adjustment_id: int, db: Session = Depends(get_db)):
    db_adjustment = get_stock_adjustment(db=db, adjustment_id=adjustment_id)
    if not db_adjustment:
        raise HTTPException(status_code=404, detail="Stock adjustment not found")
    return db_adjustment

@app.put("/stock-adjustments/{adjustment_id}", response_model=StockAdjustmentResponse, tags=["Stock Adjustments"])
async def update_adjustment_api(adjustment_id: int, adjustment_update: StockAdjustmentUpdate, db: Session = Depends(get_db)):
    updated_adjustment = update_stock_adjustment(db=db, adjustment_id=adjustment_id, adjustment_update=adjustment_update)
    return updated_adjustment

@app.delete("/stock-adjustments/{adjustment_id}", response_model=dict, tags=["Stock Adjustments"])
async def delete_adjustment_api(adjustment_id: int, db: Session = Depends(get_db)):
    result = delete_stock_adjustment(db=db, adjustment_id=adjustment_id)
    return result

# Stock Transfers endpoints
@app.post("/stock-transfers", response_model=dict, status_code=201, tags=["Stock Transfers"])
async def create_transfer_api(transfer: StockTransferCreate, db: Session = Depends(get_db)):
    db_transfer = create_stock_transfer(db=db, transfer=transfer)
    return {"message": "Stock transfer created (PENDING)", "id": db_transfer.id}

@app.get("/stock-transfers", response_model=StockTransferList, tags=["Stock Transfers"])
async def list_transfers(db: Session = Depends(get_db), skip: int = 0):
    transfers_list = get_stock_transfers(db=db, skip=skip)
    return StockTransferList(transfers=transfers_list, total_count=len(transfers_list))

@app.get("/stock-transfers/{transfer_id}", response_model=StockTransferResponse, tags=["Stock Transfers"])
async def get_transfer_api(transfer_id: int, db: Session = Depends(get_db)):
    db_transfer = get_stock_transfer(db=db, transfer_id=transfer_id)
    if not db_transfer:
        raise HTTPException(status_code=404, detail="Stock transfer not found")
    return db_transfer

@app.put("/stock-transfers/{transfer_id}/status/{status}", response_model=dict, tags=["Stock Transfers"])
async def update_transfer_status(transfer_id: int, status: str, 
                                shipping_details: str = None,
                                db: Session = Depends(get_db)):
    db_transfer = update_stock_transfer_status(db=db, transfer_id=transfer_id, 
                                             status=status, shipping_details=shipping_details)
    return {"message": f"Transfer status updated to {status}", "id": db_transfer.id}

@app.delete("/stock-transfers/{transfer_id}", response_model=dict, tags=["Stock Transfers"])
async def delete_transfer_api(transfer_id: int, db: Session = Depends(get_db)):
    result = delete_stock_transfer(db=db, transfer_id=transfer_id)
    return result

@app.post("/stock-transfers/bulk-import", response_model=dict, tags=["Stock Transfers"])
async def bulk_import_transfers_api(
    csv_file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    if not csv_file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="File must be CSV")
    result = bulk_import_transfers(db, csv_file)
    return result

@app.get("/stock-transfers/sample-csv", tags=["Stock Transfers"])
async def download_sample_csv():
    csv_content = """product_sku,quantity,notes
SP001234,50,Transfer from Central to Branch
SP001235,25,Urgent transfer
"""
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sample_stock_transfer.csv"}
    )

# Purchases endpoints
@app.post("/purchases", response_model=dict, status_code=201, tags=["Purchases"])
async def create_purchase_api(purchase: PurchaseCreate, db: Session = Depends(get_db)):
    db_purchase = create_purchase(db=db, purchase_data=purchase)
    return {"message": "Purchase created successfully", "id": db_purchase.id, "total": db_purchase.total}

@app.get("/purchases", response_model=PurchaseList, tags=["Purchases"])
async def list_purchases(db: Session = Depends(get_db), skip: int = 0):
    purchases_list = get_purchases(db=db, skip=skip)
    return PurchaseList(purchases=purchases_list, total_count=len(purchases_list))

@app.get("/purchases/{purchase_id}", response_model=PurchaseResponse, tags=["Purchases"])
async def get_purchase_api(purchase_id: int, db: Session = Depends(get_db)):
    db_purchase = get_purchase_by_id(db=db, purchase_id=purchase_id)
    if db_purchase is None:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return db_purchase

@app.put("/purchases/{purchase_id}/payment", response_model=dict, tags=["Purchases"])
async def add_payment_api(purchase_id: int, paid_amount: float, db: Session = Depends(get_db)):
    updated_purchase = update_purchase_payment(db=db, purchase_id=purchase_id, paid_amount=paid_amount)
    return {
        "message": "Payment added successfully",
        "paid": updated_purchase.paid,
        "due": updated_purchase.due,
        "payment_status": updated_purchase.payment_status
    }

@app.put("/purchases/{purchase_id}/status/{status}", response_model=dict, tags=["Purchases"])
async def update_purchase_status(purchase_id: int, status: str, db: Session = Depends(get_db)):
    purchase = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    purchase.status = status
    db.commit()
    db.refresh(purchase)
    return {"message": f"Purchase status updated to {status}"}

@app.post("/purchases/{purchase_id}/items", response_model=dict, status_code=201, tags=["Purchases"])
async def create_purchase_item_api(purchase_id: int, item: PurchaseItemCreate, db: Session = Depends(get_db)):
    db_item = create_purchase_item(db=db, purchase_id=purchase_id, item=item)
    return {"message": "Purchase item created", "id": db_item.id}

@app.get("/purchases/{purchase_id}/items", response_model=List[PurchaseItemResponse], tags=["Purchases"])
async def list_purchase_items(purchase_id: int, db: Session = Depends(get_db)):
    items = get_purchase_items(db=db, purchase_id=purchase_id)
    return items

# Purchase Orders endpoints
@app.post("/purchase-orders", response_model=dict, status_code=201, tags=["Purchase Orders"])
async def create_po_api(order: PurchaseOrderCreate, db: Session = Depends(get_db)):
    db_order = create_purchase_order(db=db, order=order.model_dump())
    return {"message": "Purchase order created", "id": db_order.id}

@app.get("/purchase-orders", response_model=PurchaseOrderList, tags=["Purchase Orders"])
async def list_po(db: Session = Depends(get_db), skip: int = 0):
    orders_list = get_purchase_orders(db=db, skip=skip)
    return PurchaseOrderList(orders=orders_list.orders, total_count=orders_list.total_count)

@app.get("/purchase-orders/{order_id}", response_model=PurchaseOrderResponse, tags=["Purchase Orders"])
async def get_po_api(order_id: int, db: Session = Depends(get_db)):
    db_order = get_purchase_order(db=db, order_id=order_id)
    if not db_order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return db_order

@app.put("/purchase-orders/{order_id}/status/{status}", response_model=dict, tags=["Purchase Orders"])
async def update_po_status(order_id: int, status: str, db: Session = Depends(get_db)):
    db_order = update_purchase_order_status(db=db, order_id=order_id, status=status)
    return {"message": f"Purchase order status updated to {status}", "id": db_order.id}

@app.delete("/purchase-orders/{order_id}", response_model=dict, tags=["Purchase Orders"])
async def delete_po_api(order_id: int, db: Session = Depends(get_db)):
    result = delete_purchase_order(db=db, order_id=order_id)
    return result

# Purchase Returns endpoints
@app.post("/purchase-returns", response_model=dict, status_code=201, tags=["Purchase Returns"])
async def create_return_api(return_data: PurchaseReturnCreate, db: Session = Depends(get_db)):
    db_return = create_purchase_return(db=db, return_data=return_data)
    return {"message": "Purchase return created successfully", "id": db_return.id, "total": db_return.total}

@app.get("/purchase-returns", response_model=PurchaseReturnList, tags=["Purchase Returns"])
async def list_returns(db: Session = Depends(get_db), skip: int = 0):
    returns_list = get_purchase_returns(db=db, skip=skip)
    return PurchaseReturnList(returns=returns_list, total_count=len(returns_list))

@app.get("/purchase-returns/{return_id}", response_model=PurchaseReturnResponse, tags=["Purchase Returns"])
async def get_return_api(return_id: int, db: Session = Depends(get_db)):
    db_return = get_purchase_return_by_id(db=db, return_id=return_id)
    if db_return is None:
        raise HTTPException(status_code=404, detail="Purchase return not found")
    return db_return

@app.put("/purchase-returns/{return_id}/payment", response_model=dict, tags=["Purchase Returns"])
async def add_return_payment(return_id: int, paid_amount: float, db: Session = Depends(get_db)):
    updated_return = update_purchase_return_payment(db=db, return_id=return_id, paid_amount=paid_amount)
    return {
        "message": "Payment added successfully",
        "paid": updated_return.paid,
        "due": updated_return.due,
        "payment_status": updated_return.payment_status
    }

@app.put("/purchase-returns/{return_id}/status/{status}", response_model=dict, tags=["Purchase Returns"])
async def update_return_status(return_id: int, status: str, db: Session = Depends(get_db)):
    ret = db.query(PurchaseReturn).filter(PurchaseReturn.id == return_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Purchase return not found")
    ret.status = status
    db.commit()
    db.refresh(ret)
    return {"message": f"Purchase return status updated to {status}"}

# Debit Notes endpoints
@app.post("/debit-notes", response_model=dict, status_code=201, tags=["Debit Notes"])
async def create_debit_note_api(debit_note: DebitNoteCreate, db: Session = Depends(get_db)):
    db_debit = create_debit_note(db=db, debit_data=debit_note.model_dump())
    return {"message": "Debit note created successfully", "id": db_debit.id}

@app.get("/debit-notes", response_model=DebitNoteList, tags=["Debit Notes"])
async def list_debit_notes(db: Session = Depends(get_db), skip: int = 0):
    debit_notes = get_debit_notes(db=db, skip=skip)
    return debit_notes

@app.get("/debit-notes/{debit_id}", response_model=DebitNoteResponse, tags=["Debit Notes"])
async def get_debit_note_api(debit_id: int, db: Session = Depends(get_db)):
    db_debit = get_debit_note(db=db, debit_id=debit_id)
    if not db_debit:
        raise HTTPException(status_code=404, detail="Debit note not found")
    return db_debit

@app.put("/debit-notes/{debit_id}", response_model=DebitNoteResponse, tags=["Debit Notes"])
async def update_debit_note_api(debit_id: int, update_data: dict, db: Session = Depends(get_db)):
    updated_debit = update_debit_note(db=db, debit_id=debit_id, update_data=update_data)
    return updated_debit

@app.delete("/debit-notes/{debit_id}", response_model=dict, tags=["Debit Notes"])
async def delete_debit_note_api(debit_id: int, db: Session = Depends(get_db)):
    result = delete_debit_note(db=db, debit_id=debit_id)
    return result

# Sales Orders endpoints
@app.post("/sales-orders", response_model=dict, status_code=201, tags=["Sales Orders"])
async def create_sales_order_api(sales_order: SalesOrderCreate, db: Session = Depends(get_db)):
    db_sales = create_sales_order(db=db, sales_data=sales_order.model_dump())
    return {"message": "Sales order created successfully", "id": db_sales.id}

@app.get("/sales-orders", response_model=SalesOrderList, tags=["Sales Orders"])
async def list_sales_orders(db: Session = Depends(get_db), skip: int = 0):
    sales_orders = get_sales_orders(db=db, skip=skip)
    return sales_orders

@app.get("/sales-orders/{order_id}", response_model=SalesOrderResponse, tags=["Sales Orders"])
async def get_sales_order_api(order_id: int, db: Session = Depends(get_db)):
    db_sales = get_sales_order(db=db, order_id=order_id)
    if not db_sales:
        raise HTTPException(status_code=404, detail="Sales order not found")
    return db_sales

@app.put("/sales-orders/{order_id}", response_model=SalesOrderResponse, tags=["Sales Orders"])
async def update_sales_order_api(order_id: int, update_data: dict, db: Session = Depends(get_db)):
    updated_sales = update_sales_order(db=db, order_id=order_id, update_data=update_data)
    return updated_sales

@app.delete("/sales-orders/{order_id}", response_model=dict, tags=["Sales Orders"])
async def delete_sales_order_api(order_id: int, db: Session = Depends(get_db)):
    result = delete_sales_order(db=db, order_id=order_id)
    return result

# Sales Returns endpoints
@app.post("/sales-returns", response_model=dict, status_code=201, tags=["Sales Returns"])
async def create_sales_return_api(sales_return: SalesReturnCreate, db: Session = Depends(get_db)):
    db_return = create_sales_return(db=db, return_data=sales_return.model_dump())
    return {"message": "Sales return created successfully", "id": db_return.id}

@app.get("/sales-returns", response_model=SalesReturnList)
async def list_sales_returns(db: Session = Depends(get_db), skip: int = 0):
    returns_list = get_sales_returns(db, skip)
    return SalesReturnList(
        sales_returns=returns_list["sales_returns"],
        total_count=returns_list["total_count"]
    )

@app.get("/sales-returns/{return_id}", response_model=SalesReturnResponse, tags=["Sales Returns"])
async def get_sales_return_api(return_id: int, db: Session = Depends(get_db)):
    db_return = get_sales_return(db=db, return_id=return_id)
    if not db_return:
        raise HTTPException(status_code=404, detail="Sales return not found")
    return db_return

@app.put("/sales-returns/{return_id}", response_model=SalesReturnResponse, tags=["Sales Returns"])
async def update_sales_return_api(return_id: int, update_data: dict, db: Session = Depends(get_db)):
    updated_return = update_sales_return(db=db, return_id=return_id, update_data=update_data)
    return updated_return

@app.delete("/sales-returns/{return_id}", response_model=dict, tags=["Sales Returns"])
async def delete_sales_return_api(return_id: int, db: Session = Depends(get_db)):
    result = delete_sales_return(db=db, return_id=return_id)
    return result

# Credit Notes endpoints
@app.post("/credit-notes", response_model=dict, status_code=201, tags=["Credit Notes"])
async def create_credit_note_api(credit_note: CreditNoteCreate, db: Session = Depends(get_db)):
    db_credit = create_credit_note(db=db, credit_data=credit_note.model_dump())
    return {"message": "Credit note created successfully", "id": db_credit.id}

@app.get("/credit-notes", response_model=CreditNoteList, tags=["Credit Notes"])
async def list_credit_notes(db: Session = Depends(get_db), skip: int = 0):
    credit_notes = get_credit_notes(db=db, skip=skip)
    return credit_notes

@app.get("/credit-notes/{credit_id}", response_model=CreditNoteResponse, tags=["Credit Notes"])
async def get_credit_note_api(credit_id: int, db: Session = Depends(get_db)):
    db_credit = get_credit_note(db=db, credit_id=credit_id)
    if not db_credit:
        raise HTTPException(status_code=404, detail="Credit note not found")
    return db_credit

@app.put("/credit-notes/{credit_id}", response_model=CreditNoteResponse, tags=["Credit Notes"])
async def update_credit_note_api(credit_id: int, update_data: dict, db: Session = Depends(get_db)):
    updated_credit = update_credit_note(db=db, credit_id=credit_id, update_data=update_data)
    return updated_credit

@app.delete("/credit-notes/{credit_id}", response_model=dict, tags=["Credit Notes"])
async def delete_credit_note_api(credit_id: int, db: Session = Depends(get_db)):
    result = delete_credit_note(db=db, credit_id=credit_id)
    return result

# Customers router
from fastapi import APIRouter

router = APIRouter(prefix="/customers", tags=["Customers"])

@router.get("/", response_model=List[CustomerListItem])
def read_customers(limit: int = 10, db: Session = Depends(get_db)):  # Removed skip, limited to 10
    customers = crud.get_customers(db, limit=limit)
    return customers

@router.post("/", response_model=CustomerResponse, status_code=201)
def create_customer_endpoint(
    first_name: str,
    last_name: str,
    email: str,
    phone: str,
    address: str,
    city: str,
    state: str,
    country: str,
    postal_code: str,
    image: UploadFile = File(None),
    status: str = "Active",
    db: Session = Depends(get_db)
):
    # Create schema instance
    customer_data = CustomerCreate(
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone=phone,
        address=address,
        city=city,
        state=state,
        country=country,
        postal_code=postal_code,
        image=image,
        status=status
    )
    db_customer = create_customer(db=db, customer=customer_data)
    return CustomerResponse(
        id=db_customer.id,
        code=db_customer.code,
        first_name=db_customer.first_name,
        last_name=db_customer.last_name,
        email=db_customer.email,
        phone=db_customer.phone,
        address=db_customer.address,
        city=db_customer.city,
        state=db_customer.state,
        country=db_customer.country,
        postal_code=db_customer.postal_code,
        image_url=f"/static/{db_customer.image_path}" if db_customer.image_path else None,
        created_on=db_customer.created_on,
        status=db_customer.status
    )

@router.delete("/{customer_id}", status_code=200)
def delete_customer_endpoint(customer_id: int, db: Session = Depends(get_db)):
    deleted = delete_customer(db=db, customer_id=customer_id)
    if deleted:
        return {"message": "Customer deleted successfully"}
    raise HTTPException(status_code=404, detail="Customer not found")

@router.put("/{customer_id}", response_model=CustomerResponse)
def update_customer_endpoint(customer_id: int, customer_update: CustomerUpdate, db: Session = Depends(get_db)):
    updated = update_customer(db=db, customer_id=customer_id, customer_update=customer_update)
    if updated:
        return CustomerResponse(
            id=updated.id,
            code=updated.code,
            first_name=updated.first_name,
            last_name=updated.last_name,
            email=updated.email,
            phone=updated.phone,
            address=updated.address,
            city=updated.city,
            state=updated.state,
            country=updated.country,
            postal_code=updated.postal_code,
            image_url=f"/static/{updated.image_path}" if updated.image_path else None,
            created_on=updated.created_on,
            status=updated.status
        )
    raise HTTPException(status_code=404, detail="Customer not found")

# Include the customers router
app.include_router(router)

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])

@router.get("/", response_model=List[schemas.SupplierListItem])
def read_suppliers(db: Session = Depends(get_db)):
    suppliers = crud.get_suppliers(db)
    return suppliers

@router.post("/", response_model=schemas.SupplierResponse, status_code=201)
def create_supplier_endpoint(
    first_name: str,
    last_name: str,
    email: str,
    phone: str,
    address: str,
    city: str,
    state: str,
    country: str,
    postal_code: str,
    image: UploadFile = File(None),
    status: str = "Active",
    db: Session = Depends(get_db)
):
    # Create schema instance
    supplier_data = schemas.SupplierCreate(
        first_name=first_name,
        last_name=last_name,
        email=email,
        phone=phone,
        address=address,
        city=city,
        state=state,
        country=country,
        postal_code=postal_code,
        image=image,
        status=status
    )
    db_supplier = crud.create_supplier(db=db, supplier=supplier_data)
    return schemas.SupplierResponse(
        id=db_supplier.id,
        code=db_supplier.code,
        first_name=db_supplier.first_name,
        last_name=db_supplier.last_name,
        email=db_supplier.email,
        phone=db_supplier.phone,
        address=db_supplier.address,
        city=db_supplier.city,
        state=db_supplier.state,
        country=db_supplier.country,
        postal_code=db_supplier.postal_code,
        image_url=f"/static/{db_supplier.image_path}" if db_supplier.image_path else None,
        created_on=db_supplier.created_on,
        status=db_supplier.status
    )

@router.delete("/{supplier_id}", status_code=200)
def delete_supplier(supplier_id: int, db: Session = Depends(get_db)):
    deleted = crud.delete_supplier(db=db, supplier_id=supplier_id)
    if deleted:
        return {"message": "Supplier deleted successfully"}
    raise HTTPException(status_code=404, detail="Supplier not found")

@router.put("/{supplier_id}", response_model=schemas.SupplierResponse)
def update_supplier(supplier_id: int, supplier_update: schemas.SupplierUpdate, db: Session = Depends(get_db)):
    updated = crud.update_supplier(db=db, supplier_id=supplier_id, supplier_update=supplier_update)
    if updated:
        return schemas.SupplierResponse.model_validate(updated)
    raise HTTPException(status_code=404, detail="Supplier not found")

# Include the suppliers router
app.include_router(router)

router = APIRouter(prefix="/warehouse", tags=["Warehouses"])

@router.get("/", response_model=List[schemas.WarehouseListItem])
def read_warehouses(db: Session = Depends(get_db)):
    warehouses = crud.get_warehouses(db)
    return warehouses

@router.post("/", response_model=schemas.WarehouseResponse, status_code=201)
def create_warehouse(warehouse: schemas.WarehouseCreate, db: Session = Depends(get_db)):
    # Recalc aggregates if needed (e.g., after creation)
    db_warehouse = crud.create_warehouse(db=db, warehouse=warehouse)
    total_products = 0  # Fetch via query if needed
    return schemas.WarehouseResponse(
        id=db_warehouse.id,
        name=db_warehouse.name,
        contact_person=db_warehouse.contact_person,
        phone=db_warehouse.phone,
        total_products=total_products,
        stock=0,  # From stock
        qty=0,    # From qty
        created_on=db_warehouse.created_on,
        status=db_warehouse.status
    )

@router.delete("/{warehouse_id}", status_code=200)
def delete_warehouse(warehouse_id: int, db: Session = Depends(get_db)):
    deleted = crud.delete_warehouse(db=db, warehouse_id=warehouse_id)
    if deleted:
        return {"message": "Warehouse deleted successfully"}
    raise HTTPException(status_code=404, detail="Warehouse not found")

@router.put("/{warehouse_id}", response_model=schemas.WarehouseResponse)
def update_warehouse(warehouse_id: int, warehouse_update: schemas.WarehouseUpdate, db: Session = Depends(get_db)):
    updated = crud.update_warehouse(db=db, warehouse_id=warehouse_id, warehouse_update=warehouse_update)
    if updated:
        return schemas.WarehouseResponse.model_validate(updated)
    raise HTTPException(status_code=404, detail="Warehouse not found")

# Include the warehouse router
app.include_router(router)


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

# New: WS Endpoint for Chatbot
@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # Simple intent detect (upgrade to Grok API later for NLP)
            if "add product" in data.lower() or data.upper() == "TRIGGER_ADD_PRODUCT":
                template_msg = json.dumps({
                    "store": "string",
                    "warehouse": "string",
                    "sku": "string",
                    "slug": "string",
                    "product_name": "string",
                    "selling_type": "string",
                    "category": "string",
                    "sub_category": "string",
                    "brand": "string",
                    "unit": "string",
                    "barcode_symbology": "string",
                    "item_code": "string",
                    "description": "string",
                    "quantity": 0,
                    "price": 0,
                    "cost": 0,
                    "hsn_sac": "string",
                    "tax_amount": 0,
                    "preference_supply": "string",
                    "tax_type": "string",
                    "discount_type": "string",
                    "discount_value": 0,
                    "quantity_alert": 0,
                    "warranties": {
                        "warranty": "string",
                        "manufacturer": "string",
                        "manufactured_date": "2025-11-03",  # Matches current date
                        "expiry_on": "2025-11-03"
                    }
                }, indent=2)
                await manager.broadcast(f"ADD_PRODUCT_TEMPLATE\n***** FILL PRODUCT DETAILS *****\n{template_msg}\n***** END TEMPLATE *****")
            elif data.startswith("add_product_data:"):
                filled_text = data.split(":", 1)[1].strip()
                # Call AI agent (with DB session)
                db = next(get_db())  # Your existing DB dep
                result = await ai_agent.process_with_ai_agent(filled_text, db)
                await manager.broadcast(result)
                db.close()
            else:
                await manager.broadcast("Bot: I heard you! Say 'add product' to get started.")
    except Exception as e:
        await manager.broadcast(f"Bot: Oops—{str(e)}")
    finally:
        manager.disconnect(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)