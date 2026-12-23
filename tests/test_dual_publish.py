import runpy,tempfile,unittest
from pathlib import Path

class Dual(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.calls=[]
        self.article=[]
        self.fn=runpy.run_path('desktop/wechat_channel.py')['deliver']
        self.fn.__globals__['connect']=lambda: ({'account_name':'mock','app_id':'mock'},lambda p:'cover',self.post)
        self.data=dict(op='wxPreview',confirm='https://example.org/a',linked=True,wxTitle='测试',text='A < B')
        res=self.send()
        self.assertEqual(res['text'],'正文')
        self.data.update(accountKey=res['accountKey'],op='wxSend')
    def send(self):
        return self.fn(self.data,'<script>secret</script><p>正文</p>',self.data['confirm'],'key',self.root)
    def post(self,api,data):
        self.calls.append(api)
        if api=='draft/add':
            self.article=data['articles']
            return {'media_id':'draft'}
        if api=='draft/get':return {'news_item':self.article}
        if api=='freepublish/submit':return {'publish_id':'pid'}
        return {'publish_status':0}
    def test_once(self):
        self.send()
        self.send()
        self.assertEqual(self.calls,['draft/add'])
        self.assertIn('&lt;',self.article[0]['content'])
        self.assertEqual(self.article[0]['content_source_url'],self.data['confirm'])
        self.data['formal']=True
        self.send()
        self.assertEqual(self.send()['status'],'已发布')
        self.assertEqual(self.calls.count('freepublish/submit'),1)
    def test_timeout(self):
        def fail(a,b):
            self.calls.append(a)
            raise TimeoutError
        self.post=fail
        with self.assertRaises(TimeoutError):self.send()
        self.assertTrue(self.send()['locked'])
        self.assertEqual(len(self.calls),1)
    def test_denied(self):
        self.data.update(formal=True,linked=False)
        post=self.post
        self.post=lambda a,b: {'errcode':48001} if a=='freepublish/submit' else post(a,b)
        self.assertIn('48001',self.send()['status'])
        self.assertFalse(self.article[0]['content_source_url'])
        self.post=post
        self.send()
        self.assertEqual(self.calls.count('draft/add'),1)
