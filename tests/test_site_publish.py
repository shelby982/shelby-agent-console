import hashlib,runpy,tempfile,unittest
from pathlib import Path

root=Path(__file__).resolve().parents[1]
apply=runpy.run_path(str(root/'desktop/site_store.py'))['apply']
snapshot=runpy.run_path(str(root/'desktop/publish.py'))['snapshot']

class TestSite(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.data=dict(base=str(self.base),key='1'*24,title='春天 <a>',version='v1',content='<h1>test</h1>')
        self.page=self.base/'public'/('1'*24+'.html')

    def test_publish(self):
        old=apply(dict(self.data,op='publish'))
        self.assertEqual(apply(dict(self.data,op='status')),old)
        self.assertIn('春天 &lt;a&gt;',self.page.with_name('index.html').read_text())
        self.assertIn('&lt;h1&gt;test',self.page.read_text())
        with self.assertRaises(ValueError):apply(dict(self.data,op='withdraw'))
        new=apply(dict(self.data,op='publish',previous=old,version='v2',content='新版本'))
        self.assertIn('新版本',self.page.read_text())
        with self.assertRaises(ValueError):apply(dict(self.data,previous=old,op='withdraw'))
        apply(dict(self.data,previous=new,op='withdraw'))
        self.assertFalse(self.page.exists())
        self.assertNotIn('春天',self.page.with_name('index.html').read_text())

    def test_guard(self):
        f=self.base/'index.html'
        entry=dict(id='x',status='已交付',page={})
        c=dict(ROOT=self.base,request=lambda *_:dict(items=[entry]))
        for text in ['<img src="other.png">','file:///secret','<h1>OK</h1>']:
            f.write_text(text)
            h=hashlib.sha256(f.read_bytes()).hexdigest()
            entry['page']['hash']=h
            req=dict(id='x',version=h)
            if 'OK' in text:self.assertEqual(snapshot(c,req),text)
            else:
                with self.assertRaises(ValueError):snapshot(c,req)
        f.write_text('changed')
        with self.assertRaises(ValueError):snapshot(c,req)
        with self.assertRaises(ValueError):apply(dict(self.data,key='../outside',op='publish'))

    def test_page_title(self):
        title=runpy.run_path(str(root/'desktop/publish.py'))['page_title']
        self.assertEqual(title('<title>A &amp; B</title><h1>short</h1>'),'A & B')
        self.assertEqual(title('<svg><title>icon</title></svg><h1>A<br><em>B</em></h1>'),'A B')
        self.assertEqual(title('<pre>text</pre>'),'')
