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
import sys
import uuid
import shutil
import tempfile
import traceback
import zipfile
from pathlib import Path
from datetime import datetime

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

app = Flask(__name__)
CORS(app, origins=["chrome-extension://*", "http://localhost:*"])

# Temp directory for processing
TEMP_DIR = Path(tempfile.gettempdir()) / "clawd-ai"
TEMP_DIR.mkdir(exist_ok=True)

# Supported file types
IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif', '.heic', '.avif'}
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
        
        return send_file(
            str(actual_output),
            as_attachment=True,
            download_name=clean_name,
            mimetype=uploaded.mimetype or 'application/octet-stream'
        )
    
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
        
        # Step 1: Remove visible watermarks
        if mode in ('visible', 'visible_metadata', 'all'):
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
            try:
                from remove_ai_watermarks.metadata import strip_metadata
                strip_metadata(str(current_file), str(current_file))
                result['operations'].append({
                    'type': 'metadata',
                    'success': True
                })
            except ImportError:
                # Try basic EXIF stripping with Pillow
                try:
                    _strip_basic_metadata(current_file)
                    result['operations'].append({
                        'type': 'metadata',
                        'success': True,
                        'note': 'basic strip (pillow only)'
                    })
                except Exception as e2:
                    result['operations'].append({
                        'type': 'metadata',
                        'success': False,
                        'error': str(e2)
                    })
            except Exception as e:
                result['operations'].append({
                    'type': 'metadata',
                    'success': False,
                    'error': str(e)
                })
        
        # Step 3: Invisible removal (GPU required)
        if mode == 'all':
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


def _strip_pdf_metadata(input_path, output_path, mode='metadata'):
    """Strip AI-related metadata from a PDF file and clean embedded pictures."""
    reader = PdfReader(str(input_path))
    writer = PdfWriter()
    
    # Copy all pages
    for page in reader.pages:
        writer.add_page(page)

    images_cleaned = 0
    images_skipped = 0
    for page in writer.pages:
        try:
            images = list(page.images)
        except Exception:
            continue
        for image_file in images:
            if image_file.image is None:
                images_skipped += 1
                continue
            try:
                image_file.replace(_clean_pil_image(image_file.image, mode))
                images_cleaned += 1
            except Exception:
                images_skipped += 1
                traceback.print_exc()
    
    # Remove metadata that reveals AI origin
    writer.add_metadata({
        '/Producer': '',
        '/Creator': '',
        '/Author': '',
    })
    
    # Remove XMP metadata if present
    if hasattr(writer, '_root_object') and '/Metadata' in writer._root_object:
        del writer._root_object['/Metadata']
    
    with open(str(output_path), 'wb') as f:
        writer.write(f)
    return {'images_cleaned': images_cleaned, 'images_skipped': images_skipped}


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
                    data = zin.read(item.filename)
                    
                    if item.filename == 'docProps/core.xml':
                        data = _clean_docx_core_xml(data)
                    elif item.filename == 'docProps/app.xml':
                        data = _clean_docx_app_xml(data)
                    elif item.filename.startswith('word/media/'):
                        suffix = Path(item.filename).suffix.lower()
                        if suffix in IMAGE_EXTENSIONS:
                            cleaned = _clean_image_bytes(data, suffix, mode)
                            if cleaned != data:
                                images_cleaned += 1
                            data = cleaned
                    
                    zout.writestr(item, data)
    except Exception:
        traceback.print_exc()
        shutil.copy2(str(input_path), str(output_path))
        return {'images_cleaned': 0, 'images_skipped': 0}
    return {'images_cleaned': images_cleaned, 'images_skipped': 0}


def _clean_docx_core_xml(data):
    """Remove AI-revealing fields from DOCX core.xml."""
    import xml.etree.ElementTree as ET
    
    try:
        root = ET.fromstring(data)
        
        # Namespaces used in core.xml
        ns = {
            'cp': 'http://schemas.openxmlformats.org/package/2006/metadata/core-properties',
            'dc': 'http://purl.org/dc/elements/1.1/',
            'dcterms': 'http://purl.org/dc/terms/',
        }
        
        # Clear fields that might reveal AI origin
        for tag in ['dc:creator', 'cp:lastModifiedBy', 'dc:description']:
            prefix, local = tag.split(':')
            for elem in root.findall(f'.//{{{ns[prefix]}}}{local}'):
                elem.text = ''
        
        return ET.tostring(root, encoding='unicode', xml_declaration=True).encode('utf-8')
    except:
        return data


def _clean_docx_app_xml(data):
    """Remove AI-revealing fields from DOCX app.xml."""
    import xml.etree.ElementTree as ET
    
    try:
        root = ET.fromstring(data)
        ns = 'http://schemas.openxmlformats.org/officeDocument/2006/extended-properties'
        
        for tag_name in ['Application', 'AppVersion', 'Company']:
            for elem in root.findall(f'.//{{{ns}}}{tag_name}'):
                elem.text = ''
        
        return ET.tostring(root, encoding='unicode', xml_declaration=True).encode('utf-8')
    except:
        return data


def _strip_basic_metadata(file_path):
    """Strip basic EXIF/metadata using Pillow (fallback)."""
    from PIL import Image
    
    img = Image.open(str(file_path))
    
    # Remove EXIF data by saving without it
    data = list(img.getdata())
    clean_img = Image.new(img.mode, img.size)
    clean_img.putdata(data)
    
    # Preserve format
    fmt = img.format or 'PNG'
    clean_img.save(str(file_path), format=fmt)


# ─── Cleanup Helpers ───

def _schedule_cleanup(*paths):
    """Schedule temp file deletion (best-effort)."""
    import threading
    
    def _cleanup():
        import time
        time.sleep(5)  # Wait for send_file to complete
        for p in paths:
            _safe_delete(p)
    
    t = threading.Thread(target=_cleanup, daemon=True)
    t.start()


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
