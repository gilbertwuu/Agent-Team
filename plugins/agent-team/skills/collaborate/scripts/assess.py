"""Verify one proposed profile and a temporary, offline exercise before activation."""
import subprocess
from registry import *

def report(root,department,name,evidence):
    path=kit.actor(child(child(root,'departments'),department),name)
    card=validate(path)
    require(evidence.startswith('考核/') and '待按实际情况填写' not in child(path,'工作规范.md').read_text(),
            '未完成岗位培训')
    proof=kit.existing_proof(path.parent,name,evidence)
    records=documents(path,card)
    return path,dict(qualification=proof,basics_digest=handbook.digest(root),reader=kit.digest(Path(handbook.__file__)),card=kit.digest(path/CARD),
                     engine={f.name:kit.digest(f) for f in sorted(CODE.glob('*.py'))},
                     suite=kit.digest(SKILL/'tests/collaboration.py'),
                     inputs=[x['file'] for x in records])

def evaluate(root,department,name,evidence):
    path,expected=report(root,department,name,evidence)
    subprocess.run([sys.executable,'-B',str(SKILL/'tests/collaboration.py')],check=True,timeout=120)
    actual=json.loads(subprocess.check_output([sys.executable,'-B',str(CODE/'receiver.py'),
                  'probe',str(root),department,name],text=True,timeout=20))
    require(actual==['local:'+validate(path)['id'],expected['card']],'接单入口错误')
    require(report(root,department,name,evidence)[1]==expected,'考核期间变更')
    marker=child(child(path,'考核'),'协作-'+hashlib.sha256(dump(expected).encode()).hexdigest()[:24]+'.json')
    kit.put(marker,expected)
    print(dump(dict(offline='passed',record=str(marker),live=False)))

def verified(root,department,name,evidence):
    path,data=report(root,department,name,evidence)
    record=child(child(path,'考核'),'协作-'+hashlib.sha256(dump(data).encode()).hexdigest()[:24]+'.json')
    require(record.is_file() and read(record)==data,'先完成本岗协作考核')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ['root','department','role','evidence']:
        p.add_argument('--'+key,required=True)
    a=p.parse_args()
    evaluate(Path(a.root).resolve(),a.department,a.role,a.evidence)
