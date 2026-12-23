"""Tests never see the settings, conversations or gallery of the person who runs them."""
import json
import os
import tempfile
from pathlib import Path

d = Path(tempfile.mkdtemp(prefix='taos-test-'))
(d / 'config.json').write_text(json.dumps({
    'user': {'name': 'Sam', 'address': 'sir'}, 'machine': 'Laptop', 'worker': {'name': 'Worker', 'url': 'http://127.0.0.1:9/v1'},
    'hermes': {'enabled': True, 'remote_name': 'Studio', 'remote_ssh': 'studio', 'offline_profile': 'offline', 'matrix_status': 'matrix-status'},
    'dashboard': 'http://127.0.0.1:9/status', 'search': 'http://127.0.0.1:9/search', 'image_script': '/nonexistent/image.sh', 'archive': {'mount': '/nonexistent'}}))
os.environ.update(TAOS_VOICE_CONFIG=str(d / 'config.json'), TAOS_VOICE_STATE=str(d / 'state'), TAOS_GALLERY=str(d / 'gallery'))
