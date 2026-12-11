"""Browser-based HEIC/JPEG/PNG -> AI-Maker-ready JPG ZIP downloader."""
import streamlit as st
from converter import HEIC_READY, MAX_FILES, package_photos

st.set_page_config(page_title="AI-Maker 照片轉 JPG", page_icon="📷", layout="centered")
st.title("📷 AI-Maker 照片轉換")
st.caption("iPhone HEIC、JPG、PNG → JPG；每次上傳獨立資料夾，下載 ZIP。")
st.info("照片僅在本次網頁處理並產生下載檔；不會自動存到老師的 Google Drive，也不會直接送到 AI-Maker。")

student_id = st.text_input("學號（用來命名資料夾）", placeholder="例如 114001", max_chars=32)
files = st.file_uploader(
    "選取照片（可一次選很多張）", type=["heic", "heif", "jpg", "jpeg", "png"],
    accept_multiple_files=True,
    help=f"一次最多 {MAX_FILES} 張；每張最多 30 MB。",
)

if not HEIC_READY:
    st.error("目前環境尚未安裝 pillow-heif，無法轉換 HEIC；請依 README 安裝套件。")

if files:
    st.write(f"已選取 **{len(files)} 張**照片")

if st.button("開始轉換、建立 ZIP", type="primary", disabled=(not bool(files) or not bool(student_id.strip()))):
    try:
        # In-memory processing. No permanent uploads and no shared filesystem folder.
        with st.spinner("正在轉換照片…"):
            outcome = package_photos([(f.name, f.getvalue()) for f in files], student_id)
        st.session_state["result"] = outcome
        st.session_state["source_signature"] = (student_id, tuple((f.name, f.size) for f in files))
    except (ValueError, OSError, MemoryError) as exc:
        st.error(str(exc))

result = st.session_state.get("result")
if result:
    if st.session_state.get("source_signature") != (student_id, tuple((f.name, f.size) for f in (files or []))):
        st.warning("上傳清單或學號已變更，請重新按『開始轉換』。")
    else:
        if result.success:
            st.success(f"完成 {len(result.success)} 張；ZIP 內資料夾：{result.folder}")
            st.download_button("⬇️ 下載本次 JPG ZIP", data=result.zip_bytes,
                               file_name=result.zip_name, mime="application/zip", type="primary")
            with st.expander("查看重新命名結果"):
                for source, output in result.success:
                    st.text(f"{source}  →  {output}")
        if result.errors:
            st.warning(f"有 {len(result.errors)} 張未能處理：")
            for source, error in result.errors:
                st.write(f"• {source}：{error}")

st.divider()
st.markdown("**下載之後：** 解壓縮 ZIP → 取得 JPG → 進入 AI-Maker／CVAT 上傳照片。")
st.caption("注意：轉 JPG 不是影像增強，也不會產生或修改 YOLO 標註。若已有標註，仍要確認方向、尺寸及每張影像對應。")
