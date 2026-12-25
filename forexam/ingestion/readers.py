from functools import lru_cache

from .office import legacy, slides, word


@lru_cache(maxsize=1)
def ocr_engine():
    import cv2
    from rapidocr import RapidOCR

    cv2.setNumThreads(2)
    return RapidOCR(
        params={
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            "Global.log_level": "warning",
        }
    )


def recognize(image):
    image.thumbnail((2200, 2200))
    result = ocr_engine()(image.convert("RGB"))
    return "\n".join(result.txts or ())


def picture(path, progress):
    from PIL import Image, ImageOps

    progress("本地 OCR 识别图片")
    with Image.open(path) as image:
        image.draft("RGB", (2200, 2200))
        image.thumbnail((2200, 2200))
        yield "图片 · OCR", recognize(ImageOps.exif_transpose(image))


def pdf(path, progress):
    import pymupdf
    from PIL import Image

    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF 已加密，请先解密后再导入")
        for i, page in enumerate(doc, 1):
            progress(f"PDF 第 {i} / {len(doc)} 页")
            text = page.get_text("text", sort=True).strip()
            location = f"第 {i} 页"
            if not text or (len(text) < 30 and page.get_images()):
                progress(f"本地 OCR · 第 {i} / {len(doc)} 页")
                scale = min(2.5, 2100 / max(page.rect.width, page.rect.height, 1))
                pix = page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale),
                    colorspace=pymupdf.csRGB,
                    alpha=False,
                )
                detected = recognize(
                    Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                )
                if len(detected) > len(text):
                    location += " · OCR"
                    text = detected
            yield location, text


def plain(path, progress):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gb18030")
    if "\0" in text:
        raise ValueError("无法读取二进制文本")
    yield "全文", text


READERS = {
    ".pdf": pdf,
    ".pptx": slides,
    ".docx": word,
    ".doc": legacy,
    ".ppt": legacy,
    ".txt": plain,
    ".md": plain,
    ".png": picture,
    ".jpg": picture,
    ".jpeg": picture,
}


def read(path, progress):
    parts = []
    for location, text in READERS[path.suffix.lower()](path, progress):
        parts.append((location, text.replace("\x00", "").strip()))
    if not any(text for _, text in parts):
        raise ValueError("未提取到文字。纯图片课件请先导出为 PDF，以便逐页识别")
    return parts
