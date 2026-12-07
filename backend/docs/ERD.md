# ERD - Database Admin Panel (PostgreSQL)

```mermaid
erDiagram
    users ||--o{ user_menu_permissions : has
    menus ||--o{ user_menu_permissions : "is granted by"
    menus ||--o{ menus : "parent_id"
    users ||--o{ refresh_tokens : owns
    users ||--o{ audit_logs : "acts in"

    users ||--o{ activities : "assignee_id"
    users ||--o{ projects : "owner_id"
    users ||--o{ project_members : "member"
    projects ||--o{ project_members : has
    projects ||--o{ project_tasks : "phases & tasks"
    projects ||--o{ project_files : attachments
    users ||--o{ project_tasks : "assignee_id"
    users ||--o{ project_files : "uploaded_by"
    projects ||--o{ activities : "project_id (optional)"
    activity_categories ||--o{ activities : "category_id (optional)"

    inv_categories ||--o{ inv_category_fields : "dynamic fields"
    inv_categories ||--o{ inv_models : categorizes
    inv_departments ||--o{ inv_transactions : "from_dept_id"
    inv_departments ||--o{ inv_transactions : "to_dept_id"
    inv_models ||--o{ inv_transactions : model_id
    inv_transactions ||--o{ inv_transaction_files : attachments
    users ||--o{ inv_transactions : created_by
    users ||--o{ inv_transaction_files : uploaded_by
    inv_departments ||--o{ inv_assets : department_id
    inv_vlans ||--o{ inv_assets : vlan_id
    inv_models ||--o{ inv_assets : model_id

    activities {
        int id PK
        string title
        text description
        date activity_date
        time start_time
        time end_time
        enum status "started | in_progress | solved"
        enum priority "low | medium | high"
        int assignee_id FK
        int project_id FK
        int category_id FK
        int created_by FK
        timestamptz closed_at
    }
    activity_categories {
        int id PK
        string name UK "Support User | Monthly | Troubleshooting"
        string color "green | teal | blue | purple | amber | pink | red | gray"
    }
    projects {
        int id PK
        string code UK "PRJ-001"
        string name
        text description
        date start_date
        date due_date
        enum status "accepted | started | in_progress | completed | cancelled"
        enum priority
        int owner_id FK
        string color
        int created_by FK
        timestamptz closed_at
    }
    project_members {
        int id PK
        int project_id FK
        int user_id FK
    }
    project_tasks {
        int id PK
        int project_id FK
        string phase "Planning | Execution | Monitoring | Closeout | custom"
        string phase_color "teal | amber | blue | pink | purple | green"
        string title
        text description
        date start_date
        date due_date
        enum status "accepted | started | in_progress | completed | cancelled"
        int assignee_id FK
        int sort_order
        timestamptz closed_at
    }
    project_files {
        int id PK
        int project_id FK
        string original_name
        string stored_name
        string content_type
        int size_bytes
        int uploaded_by FK
        timestamptz created_at
    }
    users {
        int id PK
        string username UK
        string full_name
        string email
        string password_hash "argon2id"
        bool is_active
        bool is_superadmin
        bool must_change_password
        timestamptz last_login_at
        timestamptz created_at
        timestamptz updated_at
    }
    menus {
        int id PK
        string code UK "permission key, never change"
        string name
        string group_name
        string icon
        string path
        int parent_id FK
        int sort_order
        bool is_active
    }
    user_menu_permissions {
        int id PK
        int user_id FK
        int menu_id FK
        enum access_level "read | write"
    }
    refresh_tokens {
        int id PK
        int user_id FK
        string token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
    }
    audit_logs {
        int id PK
        int actor_user_id FK
        string action
        string target
        jsonb detail
        timestamptz created_at
    }
    inv_departments {
        int id PK
        string name UK
        bool is_stock
    }
    inv_categories {
        int id PK
        string name UK
    }
    inv_category_fields {
        int id PK
        int category_id FK
        string key "UK with category_id"
        string label
        string field_type "text | number | select | date"
        string unit
        jsonb options
        string default_value
        bool is_required
        int sort_order
        bool is_active
    }
    inv_models {
        int id PK
        string name UK
        int category_id FK
    }
    inv_vlans {
        int id PK
        string name UK
        string vlan_no
        string prefix UK
        text note
    }
    inv_transactions {
        int id PK
        date tx_date
        string tx_type "purchase | transfer | return"
        int from_dept_id FK
        int to_dept_id FK
        string source_name "vendor for purchase"
        int model_id FK
        int qty
        string reference
        text notes
        int created_by FK
        timestamptz created_at
    }
    inv_transaction_files {
        int id PK
        int transaction_id FK
        string original_name
        string stored_name
        string content_type
        int size_bytes
        int uploaded_by FK
        timestamptz created_at
    }
    inv_assets {
        int id PK
        string asset_code UK "AST-0001"
        string area
        int department_id FK
        int vlan_id FK
        int model_id FK
        string user_name
        string ad_user
        string ip_address
        jsonb attributes "dynamic category values"
        timestamptz created_at
        timestamptz updated_at
    }
    inv_ip_entries {
        int id PK
        string ip UK
        string department
        text description
        string ip_type
        string ad_user
        text remark
        timestamptz created_at
        timestamptz updated_at
    }
    inv_settings {
        string key PK
        string value
    }
```

Rules:
- `user_menu_permissions` is unique on (`user_id`, `menu_id`). No row means no access. `write` includes `read`.
- `menus.group_name` is the sidebar group label (not in the original design, added so the sidebar can group menus).
- Every schema change goes through an Alembic migration in `backend/migrations/versions/`.
