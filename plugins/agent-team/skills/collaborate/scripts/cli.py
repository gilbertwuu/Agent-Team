"""Read-only isolated Codex host. Only the owner receives a directory tool."""
import os,sys,tempfile,subprocess,json,shutil
from pathlib import Path
from registry import require,dump

def executable():
 app=Path('/Applications/Codex.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex')
 cli=os.environ.get('AGENT_TEAM_CODEX') or (str(app) if app.is_file() else shutil.which('codex'))
 require(cli and Path(cli).is_absolute() and Path(cli).is_file(),'Codex CLI unavailable')
 return cli
def execute(script,args,rules,task,shape,timeout=360):
 CLI=executable()
 env={k:os.environ[k] for k in ('HOME','USER','LOGNAME','TMPDIR','LANG','SSL_CERT_FILE') if k in os.environ}
 env['PATH']='/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin'
 with tempfile.TemporaryDirectory(prefix='team-consult-') as work:
  opts=dict(cwd=work,env=env,text=True,capture_output=True)
  status=subprocess.run([CLI,'login','status'],timeout=15,**opts)
  require(status.returncode==0 and 'Logged in using ChatGPT' in status.stdout+status.stderr,'login')
  Path(work,'shape.json').write_text(dump(shape))
  cmd=[CLI,'exec','--ignore-user-config','--ephemeral','--skip-git-repo-check','--sandbox','read-only','--json','--output-schema','shape.json']
  for flag in 'shell_tool unified_exec apps plugins memories multi_agent remote_plugin shell_snapshot browser_use browser_use_external in_app_browser hooks'.split():
   cmd+=['--disable',flag]
  for key,val in dict(approval_policy="never",forced_login_method="chatgpt",web_search="disabled",project_doc_max_bytes=0,model_reasoning_effort="medium",developer_instructions=rules,**({'mcp_servers.employee.command':sys.executable,'mcp_servers.employee.args':['-B',str(script),*args],'mcp_servers.employee.required':True,'mcp_servers.employee.tool_timeout_sec':450,'mcp_servers.employee.startup_timeout_sec':20} if script else {})).items():
   cmd+=['-c',key+'='+dump(val)]
  cmd+=['--enable','skip_host_skill_discovery','-']
  return subprocess.run(cmd,input=dump(task),timeout=timeout,**opts)
