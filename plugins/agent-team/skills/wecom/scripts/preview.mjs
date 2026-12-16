import {load} from '../assets/runtime/report.mjs';
import {fileURLToPath} from 'node:url';
const data=load(process.argv[2]||fileURLToPath(new URL('../assets/runtime/sample.json',import.meta.url)),process.argv[3]);
console.log(data.parts.join('\n\n---\n\n'));
console.log(JSON.stringify({issue:data.issue,items:Object.keys(data.items).length,links:data.links.length,image:!!data.png,bytes:data.parts.map(t=>Buffer.byteLength(t)),sha256:data.hash}));
