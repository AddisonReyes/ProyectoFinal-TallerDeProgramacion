# Diagrama entidad-relación

```mermaid
erDiagram
    USERS ||--o{ INVOICES : registra
    CUSTOMERS ||--o{ INVOICES : recibe
    CATEGORIES ||--o{ PRODUCTS : clasifica
    INVOICES ||--o{ INVOICE_DETAILS : contiene
    PRODUCTS ||--o{ INVOICE_DETAILS : referencia
    PRODUCTS ||--o{ INVENTORY_MOVEMENTS : registra
    INVOICES o|--o{ INVENTORY_MOVEMENTS : origina
    USERS ||--o{ INVENTORY_MOVEMENTS : realiza
    USERS ||--o{ AUTH_SESSIONS : posee

    USERS {
        int id PK
        string username UK
        string password_hash
        string full_name
        string role
        bool is_active
        int session_version
        datetime created_at
        datetime updated_at
    }
    CUSTOMERS {
        int id PK
        string name
        string document_number UK
        string phone
        string email
        string address
        bool is_active
        bool is_final_consumer UK
        datetime created_at
        datetime updated_at
    }
    CATEGORIES {
        int id PK
        string name UK
        string name_key UK
        string description
        bool is_active
        datetime created_at
        datetime updated_at
    }
    PRODUCTS {
        int id PK
        int category_id FK
        string code UK
        string name
        string description
        int purchase_price_cents
        int sale_price_cents
        decimal stock
        decimal minimum_stock
        decimal tax_rate
        int price_version
        bool is_active
        datetime created_at
        datetime updated_at
    }
    INVOICES {
        int id PK
        string invoice_number UK
        int customer_id FK
        int user_id FK
        datetime issued_at
        int subtotal
        int discount
        int tax_amount
        int total
        string payment_method
        string status
        datetime cancelled_at
        string cancellation_reason
        int cancelled_by_user_id FK
        string cancelled_by_name
        bool is_sealed
        string idempotency_key UK
        string request_hash
        int payment_received
        int change_due
        string customer_name
        string customer_document
        string customer_phone
        string customer_email
        string customer_address
        string cashier_name
        string establishment_name
        datetime created_at
        datetime updated_at
    }
    INVOICE_DETAILS {
        int id PK
        int invoice_id FK
        int product_id FK
        string product_name
        decimal quantity
        int unit_price
        decimal tax_rate
        int tax_amount
        int discount
        int total
    }
    INVENTORY_MOVEMENTS {
        int id PK
        int product_id FK
        int invoice_id FK
        int user_id FK
        string movement_type
        decimal quantity
        decimal previous_stock
        decimal resulting_stock
        string reason
        datetime created_at
    }
    AUTH_SESSIONS {
        string id PK
        int user_id FK
        datetime expires_at
    }
    INVOICE_SEQUENCE {
        int id PK
        int last_number
    }
```

En `PRODUCTS`, los nombres físicos de las columnas de precios siguen siendo `purchase_price` y `sale_price`; el sufijo `_cents` en el diagrama indica su unidad. Los índices únicos parciales permiten varios documentos de cliente nulos y un único consumidor final. Las claves foráneas del historial restringen la eliminación de registros referenciados.
