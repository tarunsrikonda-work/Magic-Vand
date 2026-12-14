"""Synthetic files only. No live Claude account and no client blogs."""

import sys
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

SERVER_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = SERVER_DIR.parent / "remove-ai-watermarks-main" / "src"
sys.path.insert(0, str(SERVER_DIR))
sys.path.insert(0, str(SRC_DIR))

import app as server  # noqa: E402


def marked_jpeg():
    buffer = BytesIO()
    Image.new("RGB", (2, 2), (12, 34, 56)).save(buffer, format="JPEG", quality=95)
    raw = buffer.getvalue()
    payload = b"jumb c2pa Anthropic, PBC com.anthropic.claude.provided"
    segment = b"\xff\xeb" + (len(payload) + 2).to_bytes(2, "big") + payload
    return raw[:2] + segment + raw[2:]


def pdf_with_jpeg(jpeg):
    contents = b"q 2 0 0 2 0 0 cm /Im1 Do Q"
    info = b"<< /Creator (Claude) /Producer (Claude) /Author (Claude) >>"
    image = (
        b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 "
        b"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length "
        + str(len(jpeg)).encode()
        + b" >>\nstream\n"
        + jpeg
        + b"\nendstream"
    )
    content = b"<< /Length " + str(len(contents)).encode() + b" >>\nstream\n" + contents + b"\nendstream"
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 2 2] "
        b"/Resources << /XObject << /Im1 4 0 R >> >> /Contents 5 0 R >>",
        image,
        content,
        info,
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(bodies, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(bodies) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer << /Size {len(bodies) + 1} /Root 1 0 R /Info 6 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def marked_docx(jpeg):
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>Article stays</w:t></w:r></w:p></w:body></w:document>"
    ).encode()
    core = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:creator>Claude</dc:creator><cp:lastModifiedBy>Claude</cp:lastModifiedBy>"
        "<dc:description>Claude draft</dc:description></cp:coreProperties>"
    ).encode()
    custom = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="Generator">'
        "<vt:lpwstr>Claude</vt:lpwstr></property></Properties>"
    ).encode()
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>Claude</Application></Properties>"
    ).encode()
    custom_xml = b'<customXml><note>jumb c2pa</note></customXml>'
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="jpg" ContentType="image/jpeg"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/customXml/item1.xml" ContentType="application/xml"/>'
        "</Types>"
    ).encode()
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    ).encode()
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXml" '
        'Target="../customXml/item1.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        'Target="media/pic.jpg"/>'
        "</Relationships>"
    ).encode()
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/_rels/document.xml.rels", document_rels)
        archive.writestr("docProps/core.xml", core)
        archive.writestr("docProps/app.xml", app_xml)
        archive.writestr("docProps/custom.xml", custom)
        archive.writestr("customXml/item1.xml", custom_xml)
        archive.writestr("word/media/pic.jpg", jpeg)
    return buffer.getvalue(), document


MARKED_SVG = b"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg">
  <metadata>jumb c2pa Anthropic, PBC</metadata>
  <!-- jumb c2pa credential -->
  <rect id="drawing" width="10" height="10"/>
</svg>
"""


class CleanFilesTest(unittest.TestCase):
    def test_anthropic_credential_is_named(self):
        from remove_ai_watermarks._internal.c2pa import _populate_registry_fields
        from remove_ai_watermarks._internal.constants import (
            C2PA_ACTIONS,
            C2PA_AI_VENDORS,
            C2PA_CLAIM_GENERATOR_PLATFORMS,
        )

        issuers = [vendor.issuer for vendor in C2PA_AI_VENDORS]
        self.assertIn(b"Anthropic, PBC", issuers)
        anthropic = next(vendor for vendor in C2PA_AI_VENDORS if vendor.issuer == b"Anthropic, PBC")
        self.assertFalse(anthropic.synthid)
        self.assertIn(("anthropic files", "Claude (Anthropic)"), C2PA_CLAIM_GENERATOR_PLATFORMS)
        self.assertEqual(C2PA_ACTIONS[b"com.anthropic.claude.provided"], "claude.provided")

        info = {}
        _populate_registry_fields(
            b"jumb c2pa Anthropic, PBC Anthropic Files com.anthropic.claude.provided",
            info,
        )
        self.assertIn("Anthropic, PBC", info["issuer"])
        self.assertIn("claude.provided", info["actions"])
        self.assertNotIn("synthid_watermark", info)

    def test_jpeg_credential_is_removed(self):
        source = server.TEMP_DIR / "marked.jpg"
        output = server.TEMP_DIR / "marked_out.jpg"
        source.write_bytes(marked_jpeg())
        try:
            result = server.process_image(source, output, "metadata")
            cleaned = output.read_bytes()
            self.assertTrue(result["success"])
            self.assertFalse(server._credential_in(cleaned))
            self.assertFalse(result["credential_remaining"])
            self.assertTrue(cleaned.startswith(b"\xff\xd8"))
        finally:
            source.unlink(missing_ok=True)
            output.unlink(missing_ok=True)

    def test_pdf_keeps_pages_and_drops_credential(self):
        source = server.TEMP_DIR / "marked.pdf"
        output = server.TEMP_DIR / "marked_out.pdf"
        source.write_bytes(pdf_with_jpeg(marked_jpeg()))
        try:
            result = server.process_document(source, output, "metadata")
            cleaned = output.read_bytes()
            self.assertTrue(result["success"])
            self.assertFalse(server._credential_in(cleaned))
            self.assertFalse(result["credential_remaining"])
            self.assertNotIn(b"/Creator (Claude)", cleaned)
            self.assertIn(b"/Type /Page", cleaned)
        finally:
            source.unlink(missing_ok=True)
            output.unlink(missing_ok=True)

    def test_docx_clears_properties_and_keeps_body(self):
        source = server.TEMP_DIR / "marked.docx"
        output = server.TEMP_DIR / "marked_out.docx"
        original, document = marked_docx(marked_jpeg())
        source.write_bytes(original)
        try:
            result = server.process_document(source, output, "metadata")
            self.assertTrue(result["success"])
            self.assertFalse(result["credential_remaining"])
            with zipfile.ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertEqual(archive.read("word/document.xml"), document)
                self.assertNotIn("customXml/item1.xml", names)
                core = archive.read("docProps/core.xml")
                custom = archive.read("docProps/custom.xml")
                self.assertNotIn(b"Claude", core)
                self.assertNotIn(b"Claude", custom)
                package = b"".join(archive.read(name) for name in archive.namelist())
                self.assertFalse(server._credential_in(package))
                rels = archive.read("word/_rels/document.xml.rels")
                self.assertNotIn(b"customXml", rels)
                self.assertIn(b"media/pic.jpg", rels)
        finally:
            source.unlink(missing_ok=True)
            output.unlink(missing_ok=True)

    def test_svg_drops_credential_and_keeps_drawing(self):
        source = server.TEMP_DIR / "marked.svg"
        output = server.TEMP_DIR / "marked_out.svg"
        source.write_bytes(MARKED_SVG)
        try:
            result = server.process_image(source, output, "visible_metadata")
            cleaned = output.read_bytes()
            self.assertTrue(result["success"])
            self.assertFalse(result["credential_remaining"])
            self.assertNotIn(b"c2pa", cleaned.lower())
            self.assertNotIn(b"jumb", cleaned.lower())
            self.assertIn(b'<rect id="drawing" width="10" height="10"/>', cleaned)
        finally:
            source.unlink(missing_ok=True)
            output.unlink(missing_ok=True)

    def test_gif_and_tiff_stay_in_their_own_format(self):
        for suffix, fmt in ((".gif", "GIF"), (".tiff", "TIFF")):
            source = server.TEMP_DIR / f"plain{suffix}"
            output = server.TEMP_DIR / f"plain_out{suffix}"
            Image.new("RGB", (2, 2), (1, 2, 3)).save(source, format=fmt)
            try:
                result = server.process_image(source, output, "metadata")
                self.assertTrue(result["success"], result)
                with Image.open(output) as image:
                    self.assertEqual(image.format, fmt)
            finally:
                source.unlink(missing_ok=True)
                output.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
