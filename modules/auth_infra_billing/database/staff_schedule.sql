CREATE TABLE IF NOT EXISTS lich_ca_nhan_vien (
    ma_lich_ca BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_nhan_vien INT NOT NULL REFERENCES nhan_vien (ma_nhan_vien),
    gio_bat_dau TIMESTAMP NOT NULL,
    gio_ket_thuc TIMESTAMP NOT NULL,
    bat_dau_thuc_te TIMESTAMP,
    CHECK (gio_ket_thuc > gio_bat_dau AND gio_ket_thuc <= gio_bat_dau + INTERVAL '24 hours')
);

CREATE INDEX IF NOT EXISTS idx_lich_ca_nhan_vien_gio
    ON lich_ca_nhan_vien (ma_nhan_vien, gio_bat_dau, gio_ket_thuc);
