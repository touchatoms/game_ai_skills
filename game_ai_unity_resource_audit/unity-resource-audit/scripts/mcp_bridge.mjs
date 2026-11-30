// Batch bridge uses the installed MCP server SDK. No shell commands or network clients.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
const [server, requestsFile, resultsFile] = process.argv.slice(2);
const req = createRequire(path.join(path.resolve(server), 'package.json'));
const {Client} = req('@modelcontextprotocol/sdk/client/index.js');
const {StdioClientTransport} = req('@modelcontextprotocol/sdk/client/stdio.js');
const client = new Client({name:'unity-resource-audit', version:'2.0.0'});
const transport = new StdioClientTransport({command:process.execPath, args:[path.join(path.resolve(server),'dist/index.js')], stderr:'inherit'});
const requests = JSON.parse(await fs.readFile(requestsFile,'utf8'));
let connected = false;
try {
  await client.connect(transport); connected = true;
  for (const request of requests) {
    let entry;
    try {
      const result = await client.callTool({name:request.name, arguments:request.arguments}, undefined, {timeout:60000});
      entry = {id:request.id, status:result.isError?'failed':'success', result};
    } catch (error) { entry = {id:request.id, status:'failed', error:String(error)}; }
    await fs.appendFile(resultsFile, JSON.stringify(entry)+'\n');
  }
} catch (error) {
  await fs.appendFile(resultsFile, JSON.stringify({id:'bridge',status:'failed',error:String(error)})+'\n');
  process.exitCode = 1;
} finally { if (connected) await client.close(); else await transport.close(); }
