"""Verificação 1:1 local, exclusivamente do proprietário; não identifica terceiros."""
import os, io, base64, json
from cryptography.fernet import Fernet

def cipher():
    key=os.getenv('FACE_ENCRYPTION_KEY','')
    if not key: raise ValueError('Configure FACE_ENCRYPTION_KEY.')
    return Fernet(key.encode())

def encoding(data):
    try: import face_recognition as face
    except ImportError: raise ValueError('Instale requirements-facial.txt para ativar a biometria.')
    from PIL import Image
    import numpy as np
    try:
        if not isinstance(data,str) or not data.startswith('data:image/jpeg;base64,') or len(data)>3_000_000: raise ValueError()
        raw=base64.b64decode(data.split(',',1)[1],validate=True)
        with Image.open(io.BytesIO(raw)) as image:
            if image.format!='JPEG' or image.width*image.height>2_000_000: raise ValueError()
            pixels=np.array(image.convert('RGB'))
        found=face.face_encodings(pixels)
    except Exception: raise ValueError('Imagem inválida. Use a câmera e tente novamente.')
    if len(found)!=1: raise ValueError('A captura deve conter exatamente um rosto.')
    return found[0]

def enroll(data):
    return cipher().encrypt(json.dumps(encoding(data).tolist()).encode()).decode()

def verify(data,template):
    import numpy as np
    current=encoding(data)
    original=np.array(json.loads(cipher().decrypt(template.encode())))
    return float(np.linalg.norm(original-current))<=0.48
