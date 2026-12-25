"""Generate a short-lived self-signed certificate for LOCAL LAB ONLY."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import ipaddress
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

def generate(folder,hostname):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    cert_path=folder/"server.pem"
    key_path=folder/"server.key"
    if cert_path.exists() or key_path.exists():
        raise FileExistsError("Refusing to overwrite certificate or key")
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,hostname)])
    now=datetime.now(timezone.utc)
    try: san=x509.IPAddress(ipaddress.ip_address(hostname))
    except ValueError: san=x509.DNSName(hostname)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5))
        .not_valid_after(now+timedelta(days=14)).add_extension(x509.SubjectAlternativeName([san]),critical=False)
        .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).sign(key,hashes.SHA256()))
    with key_path.open("xb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    with cert_path.open("xb") as f: f.write(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path,key_path

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--host",default="localhost")
    p.add_argument("--folder",default=".lab-tls")
    args=p.parse_args()
    print(generate(args.folder,args.host))
