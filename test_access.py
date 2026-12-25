"""Login tests: isolated databases, fake time, no real delays."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
import ks_access as access


class AccessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'access.sqlite3'
        self.day = date(2027,1,2)
        self.now = 1800000000.25

    def gate(self):
        return access._Access(self.path,today=lambda:self.day,clock=lambda:self.now)

    def legacy(self,n):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE attempts (id INTEGER PRIMARY KEY CHECK(id=1), '
                       'failures INTEGER NOT NULL CHECK(failures BETWEEN 0 AND 3), '
                       'triggered INTEGER NOT NULL CHECK(triggered=(failures=3)))')
            db.execute('INSERT INTO attempts VALUES (1,?,?)',(n,int(n==3)))

    def test_restart_midnight_and_expiry(self):
        self.assertEqual(self.gate().submit('y','20270102hhyy'),(1,0))
        self.day = date(2027,1,3)
        self.assertEqual(self.gate().submit('Y','20270102hhyy'),(2,0))
        self.assertEqual(self.gate().submit('Y','wrong'),(3,600))
        self.now += 599.5
        self.assertEqual(self.gate().submit('Y','20270103hhyy'),(3,1))
        self.assertEqual(self.gate().submit('Y','wrong'),(3,1))
        self.now += 0.5
        self.assertEqual(self.gate().submit('Y','20270103hhyy'),(0,0))
        self.assertEqual(self.gate().status(),(0,0))

    def test_empty_and_success_reset(self):
        self.gate().submit('Y','incorrect')
        for fields in [('', 'abc'),('Y','   ')]:
            with self.assertRaises(ValueError):
                self.gate().submit(*fields)
        self.assertEqual(self.gate().count(),1)
        self.assertEqual(self.gate().submit('Y','20270102hhyy'),(0,0))
        self.assertEqual(self.gate().count(),0)

    def test_legacy_partial(self):
        self.legacy(2)
        self.assertEqual(self.gate().status(),(2,0))
        self.assertEqual(self.gate().submit('Y','bad'),(3,600))

    def test_legacy_limit_only_starts_once(self):
        self.legacy(3)
        self.assertEqual(self.gate().status(),(3,600))
        self.now += 100
        self.assertEqual(self.gate().status(),(3,500))
        self.now += 500
        self.assertEqual(self.gate().submit('Y','bad'),(1,0))

    def test_invalid_state(self):
        self.path.write_bytes(b'not a database')
        with self.assertRaises(sqlite3.DatabaseError):
            self.gate().submit('Y','wrong')

    def test_window_countdown(self):
        self.legacy(3)
        root = access.tk.Tk()
        root.withdraw()
        try:
            window = access._Window(root,self.gate())
            self.assertEqual(window.button.cget('state'),'disabled')
            self.assertIn('10:00',window.warning.cget('text'))
            window.submit()
            self.assertFalse(window.success)
            self.now += 600
            window.refresh()
            self.assertEqual(window.button.cget('state'),'normal')
            self.assertEqual(self.gate().count(),0)
        finally:
            root.destroy()

    def test_window_mask_and_debounce(self):
        root = access.tk.Tk()
        root.withdraw()
        window = access._Window(root,self.gate())
        window.toggle()
        self.assertFalse(window.password.cget('show'))
        window.toggle()
        self.assertTrue(window.password.cget('show'))
        window.user.insert(0,'Y')
        window.password.insert(0,'wrong')
        window.submit()
        window.password.insert(0,'20270102hhyy')
        window.submit()
        self.assertFalse(window.success)
        self.assertEqual(self.gate().count(),1)
        window.unlock()
        window.submit()
        self.assertTrue(window.success)


if __name__=='__main__':
    unittest.main()
