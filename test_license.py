"""Ephemeral test keys only. Does not read Windows machine information."""
import base64
from datetime import date, timedelta
import json
import sys
import unittest
from unittest.mock import MagicMock, patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import ks_license as lic
import issuer


class LicenseTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.public = issuer.public_pem(self.key)
        self.device = 'ab'*32
        self.today = date.today()
        self.raw = issuer.issue(self.key,'测试账户 01',self.device)

    def test_permanent(self):
        decoded = lic.verify(self.raw,self.public,self.device)
        self.assertEqual(decoded['customer'],'测试账户 01')
        self.assertTrue(decoded['issued_at'].endswith('Z'))
        self.assertIsNone(decoded['expires_on'])
        self.assertNotIn('signature',decoded)

    def test_expiry_inclusive_and_clock(self):
        data = issuer.issue(self.key,'A',self.device,self.today)
        self.assertEqual(lic.verify(data,self.public,self.device)['expires_on'],self.today.isoformat())
        for offset in (-1,1):
            with patch.object(lic,'_today',return_value=self.today+timedelta(days=offset)):
                with self.assertRaises(ValueError):
                    lic.verify(data,self.public,self.device)

    def test_reject_invalid_signing_inputs(self):
        for args in [('',self.device,None),('A','x'*64,None),('A',self.device,''),
                     ('A',self.device,'2025-02-31'),('A',self.device,self.today-timedelta(days=1))]:
            with self.assertRaises(ValueError):
                issuer.issue(self.key,*args)

    def test_other_device_or_key(self):
        other = issuer.public_pem(Ed25519PrivateKey.generate())
        for pub,device in [(self.public,'0'*64),(other,self.device),(b'bad',self.device)]:
            with self.assertRaises(ValueError):
                lic.verify(self.raw,pub,device)

    def test_reject_format_and_tampering(self):
        for raw in [b'{}',b'[]',b'\xff',b'{' + b'"schema":1,' + self.raw[1:],
                    b'['*1200+b']'*1200,b' '*20000,self.raw.replace(b'01',b'99'),
                    self.raw.replace(b'"customer":',b'"extra":1,"customer":')]:
            with self.assertRaises(ValueError):
                lic.verify(raw,self.public,self.device)

    def test_bad_signed_fields(self):
        for field,value in [('product','wrong'),('schema',True),('schema',2),('issued_at','invalid'),
                            ('license_id',None),('expires_on','20260431'),('customer','A\nB')]:
            obj = json.loads(self.raw)
            del obj['signature']
            obj[field] = value
            obj['signature'] = base64.b64encode(self.key.sign(lic.canonical(obj))).decode()
            with self.assertRaises(ValueError):
                lic.verify(lic.canonical(obj),self.public,self.device)

    def test_private_key(self):
        pwd = 'test-only-passphrase'
        secret = issuer.encrypted_pem(self.key,pwd)
        self.assertIn(b'ENCRYPTED PRIVATE KEY',secret)
        self.assertEqual(issuer.public_pem(issuer.unlock(secret,pwd)),self.public)
        with self.assertRaises(ValueError):
            issuer.unlock(secret,'incorrect')
        with self.assertRaises(ValueError):
            issuer.encrypted_pem(self.key,'short')

    def test_device_namespace_and_normalization(self):
        reg = MagicMock()
        reg.KEY_READ,reg.KEY_WOW64_64KEY = 1,2
        with patch.dict(sys.modules,{'winreg':reg}):
            value = '87654321-1234-4321-abcd-123456789abc'
            reg.QueryValueEx.return_value = (value,1)
            device = lic.device_id()
            self.assertRegex(device,'^[0-9a-f]{64}$')
            reg.QueryValueEx.return_value = (value.upper(),1)
            self.assertEqual(lic.device_id(),device)
            reg.QueryValueEx.side_effect = OSError()
            with self.assertRaises(ValueError):
                lic.device_id()


if __name__=='__main__':
    unittest.main()
