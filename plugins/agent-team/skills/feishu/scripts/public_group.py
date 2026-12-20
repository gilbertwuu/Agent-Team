"""Verified host binds the private room and approved app identities. No secrets in skill files."""
import hashlib, json, re, uuid
def check(ok):
    if not ok:raise ValueError('群身份、内容或交付回执不符')
def plain(text):
    text=text.strip()
    check(0<len(text)<=1750 and not re.search(r'(?i)[<>\x00-\x08]|@_user_|\b(?:ou|oc|cli|om)_\w+|file://|/Users[/]|bearer\s|app_secret|access_token',text))
    return text

class Publisher:
    def __init__(self,chat,issue,owner,people,validate,post):
        self.chat,self.issue,self.owner=chat,issue,owner
        self.people,self.validate,self.post=people,validate,post
        self.final=False
        check(len({x['app'] for x in people.values()})==len({x['bot'] for x in people.values()})==len(people))
    def __call__(self,event):
        actor,dst,kind=event['actor'],event['to'],event['kind']
        check(not self.final and kind in ('ask','reply','final') and actor in self.people)
        final=kind=='final'
        check((final and actor==self.owner and dst is None) or
              (not final and dst in self.people and dst!=actor))
        text=plain(event['text'])
        if not final:
            uid=self.people[dst]['bot']
            check(re.fullmatch('ou_[A-Za-z0-9_-]+',uid) and not re.search('[<>&"]',dst))
            text='<at user_id="'+uid+'">'+dst+'</at> '+text
        key=str(uuid.uuid5(uuid.NAMESPACE_URL,self.chat+':'+self.issue+':'+str(event['step'])))
        body=dict(uuid=key,msg_type='text',content=json.dumps(dict(text=text),ensure_ascii=False))
        self.validate(actor,dst)
        m=self.post(actor,body,final)
        check(m['chat_id']==self.chat and m['sender']['id']==self.people[actor]['app']
              and m.get('message_id') and m.get('msg_type')=='text')
        tags=m.get('mentions') or []
        if final:
            check(not tags and m.get('parent_id')==self.issue)
            self.final=True
        else:
            check(len(tags)==1 and (tags[0].get('id')==uid or m.get('_verified_target')==uid or tags[0].get('name')==dst))
        return dict(verified=True,mid=m['message_id'],uuid=key,digest=hashlib.sha256(text.encode()).hexdigest())
