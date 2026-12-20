"""Read a bound inbox as a directly addressed peer. No nested delegation."""
from registry import *
from decide import reply

def receive(team,who,key,timeout,worker=reply):
    require(re.fullmatch('[a-f0-9]{40}(-ping)?',key),'bad issue')
    row=team.members()[who]
    inbox=child(team.home,key.split('-')[0])
    cfg=box.config(inbox)
    require(cfg['roles']['peer']['address']==row['address'] and
            cfg['roles']['owner']['address']==team.pin['address'],'identity mismatch')
    def act(op,arg=None):
        return box.execute(inbox,'peer',op,key,arg)
    work=act('get')['request']
    require(work['cap'] in row['skills'],'wrong capability')
    gen=act('claim')['gen']
    if key.endswith('-ping'):
        require(work['input']==key,'ping')
        act('reply',dict(gen=gen,evidence='ack:'+key,limits='无业务数据'))
        return
    require(work['input'].startswith(team.scope+'\n'),'scope mismatch')
    try:
        result=worker(team,who,work,timeout)
        require(all(isinstance(result[k],str) and 0<len(result[k].strip())<=6000 for k in ['evidence','limits']),'invalid reply')
    except Exception as exc:
        act('block',dict(gen=gen,reason='资料或执行受阻 '+type(exc).__name__))
        return
    act('reply',dict(result,gen=gen))

if __name__=='__main__':
    mode,root,*args=sys.argv[1:]
    if mode=='probe':
        department,name=args
        path=kit.actor(child(child(Path(root),'departments'),department),name)
        card=validate(path)
        documents(path,card)
        print(dump(['local:'+card['id'],kit.digest(path/CARD)]))
    else:
        require(mode=='receive','mode')
        owner,who,key,timeout=args
        receive(Team(root,owner),who,key,int(timeout))
