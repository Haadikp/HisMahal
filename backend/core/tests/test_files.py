import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from core import files
from core.errors import PayloadTooLarge, ValidationFailed


def png_bytes(size=(10, 10)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "green").save(buf, format="PNG")
    return buf.getvalue()


def jpeg_with_exif() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (8, 8), "red")
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


@pytest.mark.django_db
class TestUploads:
    def test_valid_png_is_stored_outside_web_root(self, user, settings):
        stored = files.store_upload(SimpleUploadedFile("photo.png", png_bytes()), user=user)
        path = files.absolute_path(stored)
        assert path.exists()
        assert str(settings.FILE_STORAGE_ROOT) in str(path)
        assert stored.content_type == "image/png"
        assert "photo" not in stored.storage_path  # random server-side name

    def test_exif_metadata_is_stripped(self, user):
        stored = files.store_upload(SimpleUploadedFile("a.jpg", jpeg_with_exif()), user=user)
        assert b"SecretCameraMaker" not in files.absolute_path(stored).read_bytes()

    def test_exe_renamed_to_jpg_is_rejected(self):
        exe = b"MZ\x90\x00" + b"\x00" * 200
        with pytest.raises(ValidationFailed):
            files.store_upload(SimpleUploadedFile("photo.jpg", exe))

    def test_extension_must_match_content(self):
        with pytest.raises(ValidationFailed):
            files.store_upload(SimpleUploadedFile("photo.pdf", png_bytes()))

    def test_svg_and_html_rejected(self):
        for name, data in [("x.svg", b"<svg onload=alert(1)>"), ("x.html", b"<script>")]:
            with pytest.raises(ValidationFailed):
                files.store_upload(SimpleUploadedFile(name, data))

    def test_pdf_with_javascript_rejected(self):
        evil = b"%PDF-1.7\n1 0 obj << /OpenAction << /JS (app.alert(1)) >> >>\n%%EOF"
        with pytest.raises(ValidationFailed):
            files.store_upload(SimpleUploadedFile("doc.pdf", evil))

    def test_plain_pdf_accepted(self):
        ok = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
        assert files.store_upload(SimpleUploadedFile("doc.pdf", ok)).size == len(ok)

    @override_settings(FILE_MAX_BYTES=1000)
    def test_oversized_rejected(self):
        with pytest.raises(PayloadTooLarge):
            files.store_upload(SimpleUploadedFile("big.pdf", b"%PDF-" + b"0" * 2000))

    def test_empty_and_damaged_image_rejected(self):
        with pytest.raises(ValidationFailed):
            files.store_upload(SimpleUploadedFile("e.png", b""))
        with pytest.raises(ValidationFailed):
            files.store_upload(SimpleUploadedFile("d.png", b"\x89PNG\r\n\x1a\n" + b"junk" * 10))

    def test_path_traversal_in_filename_is_neutralised(self):
        stored = files.store_upload(SimpleUploadedFile("../../etc/passwd.png", png_bytes()))
        assert stored.original_name == "passwd.png"
        assert ".." not in stored.storage_path

    def test_serve_is_download_only(self):
        stored = files.store_upload(SimpleUploadedFile("p.png", png_bytes()))
        resp = files.serve(stored)
        assert resp["Content-Disposition"].startswith("attachment")
        assert resp["X-Content-Type-Options"] == "nosniff"

    @override_settings(FILE_SERVE_WITH_X_ACCEL=True)
    def test_serve_through_nginx_in_production(self):
        stored = files.store_upload(SimpleUploadedFile("p.png", png_bytes()))
        resp = files.serve(stored)
        assert resp["X-Accel-Redirect"] == "/protected-files/" + stored.storage_path

    @override_settings(FILE_SCAN_HOOK="core.tests.test_files.reject_all")
    def test_malware_hook_can_reject(self):
        with pytest.raises(ValidationFailed):
            files.store_upload(SimpleUploadedFile("p.png", png_bytes()))


def reject_all(path) -> bool:
    return False
