CREATE TABLE IF NOT EXISTS giao_dich_ra_theo_ca (
    ma_luot_gui TEXT PRIMARY KEY,
    ma_ca_lam_viec TEXT NOT NULL,
    ma_nhan_vien INT NOT NULL REFERENCES nhan_vien (ma_nhan_vien),
    thoi_gian_ra TIMESTAMP NOT NULL,
    tien_thu NUMERIC(14, 2) NOT NULL CHECK (tien_thu >= 0),
    chi_tiet JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_giao_dich_ra_theo_ca
    ON giao_dich_ra_theo_ca (ma_ca_lam_viec, ma_nhan_vien, thoi_gian_ra);
