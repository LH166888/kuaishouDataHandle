"""Build a fresh licensed client with exactly one operator-supplied public key."""
from pathlib import Path
import sys
from cryptography.hazmat.primitives.serialization import load_pem_public_key, Encoding, PublicFormat
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path(__file__).resolve().parent


def build():
    pem = ROOT/'license_public.pem'
    if not pem.is_file():
        raise SystemExit('缺少 license_public.pem：先用管理员签发器导出公钥到项目根目录，禁止放入私钥。')
    key = load_pem_public_key(pem.read_bytes())
    if not isinstance(key,Ed25519PublicKey) or pem.read_bytes().replace(b'\r\n',b'\n') != key.public_bytes(Encoding.PEM,PublicFormat.SubjectPublicKeyInfo):
        raise SystemExit('请使用签发器导出的单一 Ed25519 公钥。')
    from PyInstaller.__main__ import run
    work = Path(sys.prefix)/'build-licensed'
    run(['--onefile','--windowed','--name','KuaishouLicensed','--workpath',str(work/'work'),
         '--specpath',str(work),'--distpath',str(work/'dist'),'--log-level','WARN',
         '--add-data',f'{pem};.','--add-data',f'{ROOT / "demo.html"};.',
         '--collect-all','playwright','--collect-all','msoffcrypto','--exclude-module','issuer',
         str(ROOT/'kuaishou_order_assistant.py')])
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(work/'dist'/'KuaishouLicensed.exe'))
    if archive.extract('license_public.pem')!=pem.read_bytes() or 'issuer' in archive.open_embedded_archive('PYZ.pyz').toc:
        raise SystemExit('公钥或发行内容验证失败。')


if __name__=='__main__':
    build()
