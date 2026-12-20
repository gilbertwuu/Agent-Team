"""Trusted local host. Never receive owner or workspace from user message content."""
import argparse
from registry import *
from network import Conversation

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',required=True)
    ap.add_argument('--owner',required=True)
    ap.add_argument('--issue',required=True)
    args=ap.parse_args()
    team=Team(args.root,args.owner)
    task=sys.stdin.read(16001)
    def deliver(event):
        print(dump(event),file=sys.stderr,flush=True)
        return dict(verified=True,mode='local-only')
    print(dump(Conversation(team,args.issue,task,deliver).run()))

if __name__=='__main__':
    main()
