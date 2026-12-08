ALTER TABLE cu_dan ADD COLUMN IF NOT EXISTS anh_dai_dien TEXT;
ALTER TABLE phuong_tien ADD COLUMN IF NOT EXISTS ho_so_xe JSONB;
ALTER TABLE yeu_cau_dang_ky_xe ADD COLUMN IF NOT EXISTS chi_tiet_dang_ky JSONB;
ALTER TABLE yeu_cau_mua_them_cho ADD COLUMN IF NOT EXISTS ma_vi_tri_mong_muon VARCHAR(20);
ALTER TABLE phuong_tien ADD COLUMN IF NOT EXISTS da_xoa BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE yeu_cau_dang_ky_xe ADD COLUMN IF NOT EXISTS ho_so_truoc_dang_ky JSONB;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'yeu_cau_dang_ky_xe'::regclass
          AND conname = 'yeu_cau_dang_ky_xe_loai_yeu_cau_check'
          AND pg_get_constraintdef(oid) LIKE '%hoat_dong_lai%'
    ) THEN
        ALTER TABLE yeu_cau_dang_ky_xe DROP CONSTRAINT IF EXISTS yeu_cau_dang_ky_xe_loai_yeu_cau_check;
        ALTER TABLE yeu_cau_dang_ky_xe ADD CONSTRAINT yeu_cau_dang_ky_xe_loai_yeu_cau_check
            CHECK (loai_yeu_cau IN ('dang_ky_moi', 'chinh_sua_thong_tin', 'ngung_dang_ky', 'hoat_dong_lai'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'yeu_cau_dang_ky_xe'::regclass
          AND conname = 'yeu_cau_dang_ky_xe_trang_thai_duyet_check'
          AND pg_get_constraintdef(oid) LIKE '%da_huy%'
    ) THEN
        ALTER TABLE yeu_cau_dang_ky_xe DROP CONSTRAINT IF EXISTS yeu_cau_dang_ky_xe_trang_thai_duyet_check;
        ALTER TABLE yeu_cau_dang_ky_xe ADD CONSTRAINT yeu_cau_dang_ky_xe_trang_thai_duyet_check
            CHECK (trang_thai_duyet IN ('cho_duyet', 'da_duyet', 'tu_choi', 'da_huy'));
    END IF;
END $$;
