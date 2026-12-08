"""M1 Dữ liệu nền: kiểm tra tính hợp lệ và tồn kho."""
import pandas as pd

from db.database import query_df


def get_stock():
    """Tồn kho hiện tại của từng vật tư; đánh dấu vật tư dưới mức tối thiểu."""
    df = query_df("""
        SELECT v.ma_vat_tu, v.ten_vat_tu, v.don_vi, v.ton_toi_thieu,
               COALESCE(SUM(l.so_luong_con), 0) AS ton_hien_tai
        FROM vat_tu v
        LEFT JOIN lo_vat_tu l ON l.ma_vat_tu = v.ma_vat_tu
        GROUP BY v.ma_vat_tu
        ORDER BY v.ma_vat_tu""")
    df["duoi_muc_toi_thieu"] = df["ton_hien_tai"] < df["ton_toi_thieu"]
    return df


def get_stock_pandas():
    """Cách tính tồn kho dùng pandas thay vì SQL GROUP BY."""
    vat_tu = query_df(
        "SELECT ma_vat_tu, ten_vat_tu, don_vi, ton_toi_thieu FROM vat_tu"
    )
    lo_vat_tu = query_df(
        "SELECT ma_vat_tu, so_luong_con FROM lo_vat_tu"
    )
    merged = vat_tu.merge(lo_vat_tu, on="ma_vat_tu", how="left")
    ton = merged.groupby("ma_vat_tu", as_index=False)["so_luong_con"].sum()
    ton["so_luong_con"] = ton["so_luong_con"].fillna(0)
    result = vat_tu.merge(ton, on="ma_vat_tu")
    result = result.rename(columns={"so_luong_con": "ton_hien_tai"})
    result["duoi_muc_toi_thieu"] = result["ton_hien_tai"] < result["ton_toi_thieu"]
    return result.sort_values("ma_vat_tu").reset_index(drop=True)


def validate_master_data():
    """Trả về các lỗi quy trình, BOM, kỹ năng và tồn kho trong dữ liệu nền."""
    issues = []
    n_tram = query_df("SELECT COUNT(*) AS n FROM tram")["n"][0]

    for row in query_df("""
        SELECT s.ma_san_pham, COUNT(q.thu_tu) AS n
        FROM san_pham s
        LEFT JOIN quy_trinh q ON q.ma_san_pham = s.ma_san_pham
        GROUP BY s.ma_san_pham""").itertuples():
        if row.n == 0:
            issues.append((
                "Quy trình", row.ma_san_pham,
                "Sản phẩm chưa có quy trình công nghệ",
            ))
        elif row.n != n_tram:
            issues.append((
                "Quy trình", row.ma_san_pham,
                f"Quy trình có {row.n} công đoạn, dây chuyền có {n_tram} trạm",
            ))

    for row in query_df("""
        SELECT s.ma_san_pham
        FROM san_pham s
        WHERE NOT EXISTS (
            SELECT 1 FROM bom b WHERE b.ma_san_pham = s.ma_san_pham
        )""").itertuples():
        issues.append((
            "BOM", row.ma_san_pham,
            "Sản phẩm chưa có định mức vật tư",
        ))

    for row in query_df("""
        SELECT t.ma_tram
        FROM tram t
        WHERE NOT EXISTS (
            SELECT 1 FROM ky_nang k
            WHERE k.ma_tram = t.ma_tram AND k.muc_thanh_thao >= 2
        )""").itertuples():
        issues.append((
            "Nhân lực", row.ma_tram,
            "Không có công nhân thành thạo (mức 2 trở lên)",
        ))

    for row in get_stock().itertuples():
        if row.duoi_muc_toi_thieu:
            issues.append((
                "Tồn kho", row.ma_vat_tu,
                f"Tồn {row.ton_hien_tai:g} dưới mức tối thiểu "
                f"{row.ton_toi_thieu:g}",
            ))

    return pd.DataFrame(issues, columns=["nhom", "doi_tuong", "van_de"])
