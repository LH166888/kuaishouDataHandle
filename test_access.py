"""Only temporary SQLite databases and injected dummy callbacks. No real power commands."""
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
import ks_access as access


class AccessTests(unittest.TestCase):
    def setUp(self):
        block = patch.object(access.subprocess, 'run', side_effect=AssertionError('Power call blocked'))
        block.start()
        self.addCleanup(block.stop)
        self.power = Mock()
        shield = patch.object(access, '_request_shutdown', self.power)
        shield.start()
        self.addCleanup(shield.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'access.sqlite3'
        self.day = date(2027,1,2)

    def gate(self):
        return access._Access(self.path,self.power,lambda:self.day)

    def test_restart_midnight_one_trigger_and_success(self):
        self.assertEqual(self.gate().submit('y','20270102hhyy'),(1,False))
        self.day = date(2027,1,3)
        self.assertEqual(self.gate().submit('Y','20270102hhyy'),(2,False))
        self.power.assert_not_called()
        self.power.side_effect = lambda: self.assertEqual(self.gate().count(),3)
        self.assertEqual(self.gate().submit('Y','wrong'),(3,True))
        self.assertEqual(self.gate().submit('Y','wrong'),(3,False))
        self.power.assert_called_once_with()
        self.assertEqual(self.gate().submit('Y','20270103hhyy'),(0,False))
        self.assertEqual(self.gate().count(),0)
        for _ in range(3):
            self.gate().submit('Y','wrong')
        self.assertEqual(self.power.call_count,2)

    def test_empty_ignored(self):
        for fields in [('', 'abc'),('Y','   ')]:
            with self.assertRaises(ValueError):
                self.gate().submit(*fields)
        self.assertEqual(self.gate().count(),0)
        self.power.assert_not_called()

    def test_callback_error_not_retried(self):
        self.power.side_effect = access._PowerError()
        with self.assertRaises(access._PowerError):
            for _ in range(3):
                self.gate().submit('Y','wrong')
        self.assertEqual(self.gate().submit('Y','wrong'),(3,False))
        self.power.assert_called_once_with()

    def test_invalid_state(self):
        self.path.write_bytes(b'not a database')
        with self.assertRaises(sqlite3.DatabaseError):
            self.gate().submit('Y','wrong')
        self.power.assert_not_called()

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
        self.power.assert_not_called()


if __name__=='__main__':
    unittest.main()
