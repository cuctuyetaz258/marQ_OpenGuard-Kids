# Migration

Schema v1 do server/models.py khởi tạo qua SQLAlchemy engine khi chạy seed hoặc server; SQLite PRAGMA user_version=1, foreign_keys=ON, busy_timeout. Sao lưu CSDL cùng OGK_MASTER_KEY trước khi nâng cấp. Chưa có migration lịch sử vì schema đầu tiên; không chạy tự động trên CSDL có schema khác.
