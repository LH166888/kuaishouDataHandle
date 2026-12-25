import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from issuer import issue, public_pem
from ks_gate import Store
import kuaishou_order_assistant as client


class GateTests(unittest.TestCase):
    def test_storage(self):
        key = Ed25519PrivateKey.generate()
        pub = public_pem(key)
        device = 'c'*64
        data = issue(key,'试用',device)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            store = Store(home,pub,device)
            with self.assertRaises(ValueError):
                store.check()
            self.assertEqual(store.check(data)['customer'],'试用')
            with self.assertRaises(ValueError):
                store.check(b'bad')
            self.assertEqual(Store(home,pub,device).check()['customer'],'试用')
            with self.assertRaisesRegex(ValueError,'校准'):
                Store(home,pub,device,lambda:date.today()-timedelta(days=1)).check()
            with self.assertRaises(ValueError):
                Store(home,pub,'d'*64).check()

    def test_order(self):
        with patch.object(client,'login',return_value=False) as login, patch('ks_gate.authorize',return_value=None) as auth, patch.object(client,'App') as app:
            client.main()
            auth.assert_not_called()
            login.return_value = True
            client.main()
            app.assert_not_called()
            auth.return_value = dict(customer='fixture',expires_on=None)
            client.main()
            app.return_value.mainloop.assert_called_once()
