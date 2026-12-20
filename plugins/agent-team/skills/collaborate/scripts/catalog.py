from registry import *
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
m=FastMCP('employee',log_level='ERROR')
def load(base,active=None):
 rows=base.members()
 busy={uid for key,r in pool.records(base.home).items() if key!=active and r['state']=='reserved' and r['until']>time.time() for uid in r['pins']}
 info=[dict(岗位=k,能力=d['skills'],可用=d['available'] and k not in busy) for k,d in rows.items()]
 co=SKILL
 files=[co/'SKILL.md',co/'pool.md',co.parent/'new-agent/references/workflow.md']
 return '本次可用目录 '+dump(info)+'\n'+'\n'.join(p.read_text() for p in files)+'\n本次采用正式池、已授权内部只读协作。独立问题可并行，有依赖的等上一步实际反馈。不得重复派单、将相同任务退回上游或绕过本人限定的来源。逐字采用目录中的岗位与能力。接单人有发起权时也可继续委托，按每一跳真实授权和剩余预算执行。宿主负责实时公开交接和唯一最终交付。只返回本轮计划，工具本身不派单。目录以外的岗位不可委托。\n'+dump(info)
@m.tool(annotations=ToolAnnotations(readOnlyHint=True,openWorldHint=False,destructiveHint=False))
def collaborate(assessment:str,gap:str)->str:
 """显式读取 new-agent:collaborate 的 SKILL.md、正式池规则和当期授权能力目录。需要同事数据、专业协助、核查或了解在岗能力时调用。assessment 是可公开的初步结论，gap 是具体缺口。"""
 return load(Team(sys.argv[1],sys.argv[2]),sys.argv[3])
if __name__=='__main__':m.run()
