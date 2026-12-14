"""
Clawd AI — Local Watermark Removal Server
==========================================
Lightweight Flask server that wraps the remove-ai-watermarks library.
The Chrome extension sends files here for processing.

Usage:
    python app.py
    # Server runs on http://localhost:5000
"""

import os
import re
import sys
import threading
import time
import uuid
import shutil
import tempfile
import traceback
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from flask import Flask, request, jsonify, send_file, render_template
from PIL import Image
from pypdf import PdfReader, PdfWriter
from flask_cors import CORS

# Add the remove-ai-watermarks source to path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent / "remove-ai-watermarks-main"
SRC_DIR = PROJECT_ROOT / "src"
if SRC_DIR.exists():
    sys.path.insert(0, str(SRC_DIR))

# Also try the installed package (pip install remove-ai-watermarks)
# by making sure site-packages is reachable
import site
for sp in site.getsitepackages():
    if sp not in sys.path:
        sys.path.append(sp)

try:
    from remove_ai_watermarks.metadata import c2pa_marker_in, strip_and_verify
except ImportError:
    c2pa_marker_in = None
    strip_and_verify = None

app = Flask(__name__)
CORS(
    app,
    origins=["chrome-extension://*", "http://localhost:*"],
    expose_headers=["X-Credential-Remaining", "X-Images-Cleaned", "X-Images-Skipped"],
)

# Temp directory for processing
TEMP_DIR = Path(tempfile.gettempdir()) / "clawd-ai"
TEMP_DIR.mkdir(exist_ok=True)

# Supported file types
IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif', '.tiff', '.tif', '.heic', '.avif', '.svg'}
_PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_SVG_METADATA_RE = re.compile(
    r"<(?:[\w.-]+:)?metadata\b[^>]*>.*?</(?:[\w.-]+:)?metadata>",
    re.IGNORECASE | re.DOTALL,
)
_SVG_METADATA_EMPTY_RE = re.compile(r"<(?:[\w.-]+:)?metadata\b[^>]*/>", re.IGNORECASE)
_SVG_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
DOCUMENT_EXTENSIONS = {'.pdf', '.docx', '.doc'}

# ─── Library availability checks ───

_visible_available = None
_metadata_available = None

def check_visible():
    """Check if visible watermark removal is available."""
    global _visible_available
    if _visible_available is None:
        try:
            from remove_ai_watermarks import watermark_registry
            _visible_available = True
        except ImportError:
            _visible_available = False
    return _visible_available

def check_metadata():
    """Check if metadata stripping is available."""
    global _metadata_available
    if _metadata_available is None:
        try:
            from remove_ai_watermarks import metadata
            _metadata_available = True
        except ImportError:
            _metadata_available = False
    return _metadata_available


# ─── Routes ───

@app.route('/', methods=['GET'])
def index():
    """Browser upload page for the marketing team."""
    return render_template('index.html', capabilities=get_capabilities())


@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'ok',
        'timestamp': datetime.now().isoformat(),
        'version': '1.0.0',
        'capabilities': get_capabilities()
    })


@app.route('/api/capabilities', methods=['GET'])
def capabilities():
    """Return available removal capabilities."""
    return jsonify(get_capabilities())


def get_capabilities():
    """Check which removal features are available."""
    caps = {
        'visible': check_visible(),
        'metadata': check_metadata(),
        'invisible': False,
        'documents': True,  # PDF metadata stripping is always available
    }
    
    # Check for invisible/diffusion support
    try:
        import torch
        caps['invisible'] = torch.cuda.is_available()
        caps['gpu'] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except ImportError:
        pass
    
    return caps


@app.route('/api/remove', methods=['POST'])
def remove_watermark():
    """
    Process an uploaded file to remove watermarks.
    
    Form fields:
        file: The file to process (multipart upload)
        mode: Removal mode (visible | metadata | visible_metadata | all)
        type: File type hint (image | document)
    
    Returns:
        The cleaned file as a download.
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    uploaded = request.files['file']
    if not uploaded.filename:
        return jsonify({'error': 'Empty filename'}), 400
    
    mode = request.form.get('mode', 'visible_metadata')
    file_type = request.form.get('type', 'image')
    
    # Create temp files
    work_id = str(uuid.uuid4())[:8]
    ext = Path(uploaded.filename).suffix.lower()
    input_path = TEMP_DIR / f"{work_id}_input{ext}"
    output_path = TEMP_DIR / f"{work_id}_output{ext}"
    
    try:
        # Save uploaded file
        uploaded.save(str(input_path))
        
        # Route to appropriate processor
        if file_type == 'document' or ext in DOCUMENT_EXTENSIONS:
            result = process_document(input_path, output_path, mode)
        else:
            result = process_image(input_path, output_path, mode)
        
        if not result['success']:
            return jsonify({'error': result.get('error', 'Processing failed')}), 500
        
        # Return the cleaned file
        actual_output = Path(result.get('output_path', output_path))
        if not actual_output.exists():
            return jsonify({'error': 'Output file not created'}), 500
        
        # Determine the clean filename
        original_name = Path(uploaded.filename).stem
        clean_name = f"{original_name}_clean{ext}"
        
        response = send_file(
            str(actual_output),
            as_attachment=True,
            download_name=clean_name,
            mimetype=uploaded.mimetype or 'application/octet-stream'
        )
        response.headers['X-Credential-Remaining'] = 'yes' if _credential_remaining(result) else 'no'
        response.headers['X-Images-Cleaned'] = str(_stat_from(result, 'images_cleaned'))
        response.headers['X-Images-Skipped'] = str(_stat_from(result, 'images_skipped'))
        return response
    
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
    
    finally:
        # Cleanup temp files (delayed to allow send_file to complete)
        _schedule_cleanup(input_path, output_path)


@app.route('/api/process-path', methods=['POST'])
def process_file_path():
    """
    Process a file already on disk (by path).
    Used when the extension can't re-download the file.
    
    Form fields:
        file_path: Absolute path to the file
        mode: Removal mode
        type: File type hint
    """
    if request.remote_addr not in ('127.0.0.1', '::1'):
        return jsonify({'error': 'process-path is only available on this computer'}), 403

    file_path = request.form.get('file_path')
    if not file_path:
        return jsonify({'error': 'No file_path provided'}), 400
    
    path = Path(file_path)
    if not path.exists():
        return jsonify({'error': f'File not found: {file_path}'}), 404
    
    mode = request.form.get('mode', 'visible_metadata')
    file_type = request.form.get('type', 'image')
    ext = path.suffix.lower()
    
    # Output next to the original file
    output_path = path.parent / f"{path.stem}_clean{ext}"
    
    try:
        if file_type == 'document' or ext in DOCUMENT_EXTENSIONS:
            result = process_document(path, output_path, mode)
        else:
            result = process_image(path, output_path, mode)
        
        return jsonify(result)
    
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e), 'success': False}), 500


@app.route('/api/identify', methods=['POST'])
def identify_watermarks():
    """
    Identify watermarks in an uploaded file without removing them.
    Returns a report of detected signals.
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    uploaded = request.files['file']
    work_id = str(uuid.uuid4())[:8]
    ext = Path(uploaded.filename).suffix.lower()
    input_path = TEMP_DIR / f"{work_id}_scan{ext}"
    
    try:
        uploaded.save(str(input_path))
        
        try:
            from remove_ai_watermarks.identify import identify
            report = identify(input_path)
            
            return jsonify({
                'filename': uploaded.filename,
                'signals_found': bool(getattr(report, 'watermarks', []) or getattr(report, 'signals', [])),
                'visible_marks': list(report.watermarks) if hasattr(report, 'watermarks') else [],
                'has_metadata': bool(getattr(report, 'ai_from_metadata', False)),
                'summary': str(report)
            })
        except ImportError:
            return jsonify({
                'error': 'Identification requires remove-ai-watermarks[visible] to be installed',
                'filename': uploaded.filename
            }), 501
    
    finally:
        _safe_delete(input_path)


# ─── Image Processing ───

def process_image(input_path, output_path, mode):
    """Process an image file to remove watermarks."""
    result = {
        'success': False,
        'type': 'image',
        'input_path': str(input_path),
        'output_path': str(output_path),
        'operations': []
    }
    
    try:
        # Copy input to output first (we'll modify output in place)
        shutil.copy2(str(input_path), str(output_path))
        current_file = output_path
        is_svg = current_file.suffix.lower() == '.svg'
        
        # Step 1: Remove visible watermarks. SVG has no raster for the visible pass.
        if not is_svg and mode in ('visible', 'visible_metadata', 'all'):
            try:
                from remove_ai_watermarks.api import remove_visible
                rv_result, removed = remove_visible(str(current_file), str(current_file))
                result['operations'].append({
                    'type': 'visible',
                    'success': True,
                    'marks_removed': list(removed) if removed else []
                })
            except ImportError:
                result['operations'].append({
                    'type': 'visible',
                    'success': False,
                    'error': 'visible removal not installed (need remove-ai-watermarks[visible])'
                })
            except Exception as e:
                result['operations'].append({
                    'type': 'visible',
                    'success': False,
                    'error': str(e)
                })
        
        # Step 2: Strip metadata
        if mode in ('metadata', 'visible_metadata', 'all'):
            if is_svg:
                cleaned = _strip_svg_credentials(current_file.read_bytes())
                current_file.write_bytes(cleaned)
                result['operations'].append({
                    'type': 'metadata',
                    'success': True,
                    'credential_remaining': _credential_in(cleaned),
                })
            else:
                result['operations'].append(_strip_raster_metadata(current_file))
        
        # Step 3: Invisible removal (GPU required)
        if not is_svg and mode == 'all':
            try:
                from remove_ai_watermarks.invisible_engine import remove_invisible
                remove_invisible(str(current_file), str(current_file), force=True)
                result['operations'].append({
                    'type': 'invisible',
                    'success': True
                })
            except ImportError:
                result['operations'].append({
                    'type': 'invisible',
                    'success': False,
                    'error': 'invisible removal not installed (need GPU + remove-ai-watermarks[qwen-zimage])'
                })
            except Exception as e:
                result['operations'].append({
                    'type': 'invisible',
                    'success': False,
                    'error': str(e)
                })
        
        result['success'] = True
        result['credential_remaining'] = _credential_remaining(result)
        return result
        
    except Exception as e:
        result['error'] = str(e)
        return result


# ─── Document Processing ───

def process_document(input_path, output_path, mode):
    """Process a document (PDF, DOCX) to strip AI metadata."""
    result = {
        'success': False,
        'type': 'document',
        'input_path': str(input_path),
        'output_path': str(output_path),
        'operations': []
    }
    
    ext = input_path.suffix.lower()
    
    try:
        if ext == '.pdf':
            image_stats = _strip_pdf_metadata(input_path, output_path, mode)
            result['operations'].append({
                'type': 'pdf_metadata',
                'success': True,
                **image_stats,
            })
        elif ext == '.docx':
            image_stats = _strip_docx_metadata(input_path, output_path, mode)
            result['operations'].append({
                'type': 'docx_metadata',
                'success': True,
                **image_stats,
            })
        elif ext == '.doc':
            shutil.copy2(str(input_path), str(output_path))
            result['operations'].append({
                'type': 'copy',
                'success': True,
                'note': 'Legacy .doc is not a zip file. Save as .docx and upload again.'
            })
        else:
            # Just copy for unsupported types
            shutil.copy2(str(input_path), str(output_path))
            result['operations'].append({
                'type': 'copy',
                'success': True,
                'note': 'Unsupported document type, copied without changes'
            })
        
        result['success'] = True
        result['credential_remaining'] = _credential_remaining(result)
        return result
        
    except Exception as e:
        result['error'] = str(e)
        # Fallback: just copy the file
        try:
            shutil.copy2(str(input_path), str(output_path))
            result['success'] = True
            result['operations'].append({
                'type': 'fallback_copy',
                'success': True,
                'note': f'Metadata strip failed ({e}), copied original'
            })
        except:
            pass
        return result


def _credential_in(data):
    """True when the bytes still carry a C2PA / JUMBF credential."""
    if c2pa_marker_in is not None:
        return bool(c2pa_marker_in(data))
    return b"jumb" in data and b"c2pa" in data.lower()


def _credential_remaining(result):
    if result.get("credential_remaining"):
        return True
    return any(op.get("credential_remaining") for op in result.get("operations", []))


def _stat_from(result, key):
    total = 0
    for op in result.get("operations", []):
        total += int(op.get(key) or 0)
    return total


def _strip_raster_metadata(current_file):
    """Strip picture credentials and report anything that is still readable."""
    if strip_and_verify is None:
        try:
            _strip_basic_metadata(current_file)
            remaining = _credential_in(current_file.read_bytes())
            return {
                "type": "metadata",
                "success": True,
                "note": "basic strip (pillow only)",
                "credential_remaining": remaining,
            }
        except Exception as error:
            return {"type": "metadata", "success": False, "error": str(error), "credential_remaining": True}
    try:
        _output, surviving = strip_and_verify(current_file, current_file)
        remaining = bool(surviving) or _credential_in(Path(_output).read_bytes())
        return {
            "type": "metadata",
            "success": True,
            "credential_remaining": remaining,
            "surviving": sorted(surviving),
        }
    except ImportError:
        try:
            _strip_basic_metadata(current_file)
            return {
                "type": "metadata",
                "success": True,
                "note": "basic strip (pillow only)",
                "credential_remaining": _credential_in(current_file.read_bytes()),
            }
        except Exception as error:
            return {"type": "metadata", "success": False, "error": str(error), "credential_remaining": True}
    except Exception as error:
        return {"type": "metadata", "success": False, "error": str(error), "credential_remaining": True}


def _strip_svg_credentials(data):
    """Drop SVG metadata elements and credential comments. Leave the drawing markup."""
    text = data.decode("utf-8", errors="surrogateescape")

    def drop_comment(match):
        comment = match.group(0)
        if _credential_in(comment.encode("utf-8", errors="surrogateescape")):
            return ""
        return comment

    text = _SVG_COMMENT_RE.sub(drop_comment, text)
    text = _SVG_METADATA_RE.sub("", text)
    text = _SVG_METADATA_EMPTY_RE.sub("", text)
    return text.encode("utf-8", errors="surrogateescape")


def _clean_image_bytes(data, suffix, mode):
    """Run the image cleaner on embedded picture bytes. Keep the original on failure."""
    work_id = str(uuid.uuid4())[:8]
    input_path = TEMP_DIR / f"{work_id}_embed_in{suffix}"
    output_path = TEMP_DIR / f"{work_id}_embed_out{suffix}"
    try:
        input_path.write_bytes(data)
        result = process_image(input_path, output_path, mode)
        if result.get('success') and output_path.exists():
            return output_path.read_bytes()
    except Exception:
        traceback.print_exc()
    finally:
        _safe_delete(input_path)
        _safe_delete(output_path)
    return data


def _clean_pil_image(image, mode):
    """Clean a PIL image and return the cleaned image."""
    work_id = str(uuid.uuid4())[:8]
    input_path = TEMP_DIR / f"{work_id}_pil_in.png"
    output_path = TEMP_DIR / f"{work_id}_pil_out.png"
    try:
        image.save(input_path, format='PNG')
        result = process_image(input_path, output_path, mode)
        if result.get('success') and output_path.exists():
            with Image.open(output_path) as cleaned:
                return cleaned.convert(image.mode) if image.mode in ('RGB', 'RGBA') else cleaned.copy()
    except Exception:
        traceback.print_exc()
    finally:
        _safe_delete(input_path)
        _safe_delete(output_path)
    return image


def _blank_pdf_info(writer):
    """Clear document properties and the catalog metadata stream."""
    writer.add_metadata({
        '/Producer': '',
        '/Creator': '',
        '/Author': '',
    })
    if hasattr(writer, '_root_object') and '/Metadata' in writer._root_object:
        del writer._root_object['/Metadata']


def _pil_from_pdf_image(image_file):
    """Return a Pillow image for a PDF XObject, including a raw JPEG stream."""
    if image_file.image is not None:
        return image_file.image
    raw = image_file.data or b''
    if raw[:2] != b'\xff\xd8':
        return None
    with Image.open(BytesIO(raw)) as opened:
        return opened.copy()


def _replace_pdf_images(writer, mode):
    """Re-encode XObjects Pillow can open. Returns (cleaned, skipped)."""
    images_cleaned = 0
    images_skipped = 0
    for page in writer.pages:
        try:
            images = list(page.images)
        except Exception:
            continue
        for image_file in images:
            pil_image = _pil_from_pdf_image(image_file)
            if pil_image is None:
                images_skipped += 1
                continue
            try:
                image_file.replace(_clean_pil_image(pil_image, mode))
                images_cleaned += 1
            except Exception:
                images_skipped += 1
                traceback.print_exc()
    return images_cleaned, images_skipped


def _write_pdf(writer, output_path):
    with open(str(output_path), 'wb') as handle:
        writer.write(handle)


def _strip_pdf_metadata(input_path, output_path, mode='metadata'):
    """Strip AI-related metadata from a PDF file and clean embedded pictures."""
    reader = PdfReader(str(input_path))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    images_cleaned, images_skipped = _replace_pdf_images(writer, mode)
    _blank_pdf_info(writer)
    _write_pdf(writer, output_path)

    if _credential_in(output_path.read_bytes()):
        # A JPEG XObject pypdf could not replace on the first pass can still
        # carry the credential inside its DCT stream. Re-encode the pictures
        # Pillow can open and write the file again.
        reader = PdfReader(str(output_path))
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        extra_cleaned, extra_skipped = _replace_pdf_images(writer, mode)
        images_cleaned += extra_cleaned
        images_skipped += extra_skipped
        _blank_pdf_info(writer)
        _write_pdf(writer, output_path)

    return {
        'images_cleaned': images_cleaned,
        'images_skipped': images_skipped,
        'credential_remaining': _credential_in(output_path.read_bytes()),
    }


def _binary_strip_pdf(input_path, output_path):
    """Simple binary copy of PDF, stripping common AI markers from info dict."""
    # For cases where pypdf is not installed, just copy the file
    # The metadata will still be there, but this is the graceful fallback
    shutil.copy2(str(input_path), str(output_path))


def _strip_docx_metadata(input_path, output_path, mode='metadata'):
    """Strip metadata from a DOCX file and clean pictures stored in word/media."""
    images_cleaned = 0
    try:
        with zipfile.ZipFile(str(input_path), 'r') as zin:
            with zipfile.ZipFile(str(output_path), 'w') as zout:
                for item in zin.infolist():
                    name = item.filename
                    if name.startswith('customXml/'):
                        continue
                    data = zin.read(name)

                    if name == '[Content_Types].xml':
                        data = _drop_custom_xml_overrides(data)
                    elif name.endswith('.rels'):
                        data = _drop_custom_xml_relationships(data)
                    elif name == 'docProps/core.xml':
                        data = _clean_docx_core_xml(data)
                    elif name == 'docProps/app.xml':
                        data = _clean_docx_app_xml(data)
                    elif name == 'docProps/custom.xml':
                        data = _clean_docx_custom_xml(data)
                    elif name.startswith('word/media/'):
                        suffix = Path(name).suffix.lower()
                        if suffix in IMAGE_EXTENSIONS:
                            cleaned = _clean_image_bytes(data, suffix, mode)
                            if cleaned != data:
                                images_cleaned += 1
                            data = cleaned

                    zout.writestr(item, data)
    except Exception:
        traceback.print_exc()
        shutil.copy2(str(input_path), str(output_path))
        return {'images_cleaned': 0, 'images_skipped': 0, 'credential_remaining': True}
    remaining = _credential_in(output_path.read_bytes())
    return {
        'images_cleaned': images_cleaned,
        'images_skipped': 0,
        'credential_remaining': remaining,
    }


def _xml_bytes(root):
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _clean_docx_core_xml(data):
    """Remove AI-revealing fields from DOCX core.xml."""
    try:
        root = ET.fromstring(data)
        ns = {
            'cp': 'http://schemas.openxmlformats.org/package/2006/metadata/core-properties',
            'dc': 'http://purl.org/dc/elements/1.1/',
        }
        for tag in ['dc:creator', 'cp:lastModifiedBy', 'dc:description']:
            prefix, local = tag.split(':')
            for elem in root.findall(f'.//{{{ns[prefix]}}}{local}'):
                elem.text = ''
        return _xml_bytes(root)
    except ET.ParseError:
        return data


def _clean_docx_app_xml(data):
    """Remove AI-revealing fields from DOCX app.xml."""
    try:
        root = ET.fromstring(data)
        ns = 'http://schemas.openxmlformats.org/officeDocument/2006/extended-properties'
        for tag_name in ['Application', 'AppVersion', 'Company']:
            for elem in root.findall(f'.//{{{ns}}}{tag_name}'):
                elem.text = ''
        return _xml_bytes(root)
    except ET.ParseError:
        return data


def _clean_docx_custom_xml(data):
    """Blank custom property values. The property names stay so Word can open the file."""
    try:
        root = ET.fromstring(data)
        for elem in root.iter():
            if elem.text:
                elem.text = ''
        return _xml_bytes(root)
    except ET.ParseError:
        return data


def _drop_named_children(data, namespace, predicate):
    try:
        ET.register_namespace('', namespace)
        root = ET.fromstring(data)
    except ET.ParseError:
        return data
    for child in list(root):
        if predicate(child):
            root.remove(child)
    return _xml_bytes(root)


def _drop_custom_xml_overrides(data):
    """Remove content-type entries for dropped customXml parts."""
    return _drop_named_children(
        data,
        _CONTENT_TYPES_NS,
        lambda child: child.attrib.get('PartName', '').lower().startswith('/customxml'),
    )


def _drop_custom_xml_relationships(data):
    """Remove relationships that point at dropped customXml parts."""
    def is_custom_xml(child):
        target = child.attrib.get('Target', '')
        kind = child.attrib.get('Type', '')
        return 'customXml' in target or kind.endswith('/customXml')

    return _drop_named_children(data, _PACKAGE_REL_NS, is_custom_xml)


def _strip_basic_metadata(file_path):
    """Strip basic EXIF/metadata using Pillow (fallback)."""
    with Image.open(str(file_path)) as img:
        fmt = img.format or 'PNG'
        mode = img.mode
        pixels = list(img.getdata())
        size = img.size
    clean_img = Image.new(mode, size)
    clean_img.putdata(pixels)
    clean_img.save(str(file_path), format=fmt)


# ─── Cleanup Helpers ───

def _schedule_cleanup(*paths):
    """Schedule temp file deletion (best-effort)."""
    def _cleanup():
        time.sleep(5)  # Wait for send_file to complete
        for p in paths:
            _safe_delete(p)

    threading.Thread(target=_cleanup, daemon=True).start()


def _safe_delete(path):
    """Safely delete a file, ignoring errors."""
    try:
        Path(path).unlink(missing_ok=True)
    except:
        pass


# ─── Main ───

if __name__ == '__main__':
    print("=" * 50)
    print("  Clawd AI - Watermark Removal Server")
    print("=" * 50)
    print()
    
    caps = get_capabilities()
    print(f"  Visible removal:   {'OK' if caps['visible'] else 'Not installed'}")
    print(f"  Metadata stripping: {'OK' if caps['metadata'] else 'Not installed'}")
    print("  Document cleaning:  OK")
    print(f"  Invisible removal: {'GPU: ' + (caps.get('gpu') or '') if caps['invisible'] else 'No CUDA GPU'}")
    print()
    print(f"  Server: http://localhost:5000")
    print(f"  Temp:   {TEMP_DIR}")
    print()
    print("  Ready! Keep this window open while using the extension.")
    print("=" * 50)
    
    app.run(host='0.0.0.0', port=5000, debug=False)
