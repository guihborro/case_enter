// Run one graph of the Rivet project and print its outputs as JSON on stdout.
//
// Usage: node rivet/run_graph.mjs <graph name> [project file] < inputs.json
//
// Called by src/llm/rivet.py. Graph inputs arrive as a JSON object on stdin;
// the OpenAI key comes from the OPENAI_API_KEY environment variable.

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { runGraphInFile } from '@ironclad/rivet-node';

const DEFAULT_PROJECT = path.join(path.dirname(fileURLToPath(import.meta.url)), 'monthly_letter.rivet-project');

// Keep stdout for the result only: anything Rivet logs goes to stderr.
console.log = (...args) => console.error(...args);

async function readStdin() {
  let text = '';
  for await (const chunk of process.stdin) text += chunk;
  return text;
}

const graph = process.argv[2];
const project = process.argv[3] ?? DEFAULT_PROJECT; // another file only in evaluations
if (!graph) {
  console.error('Usage: node rivet/run_graph.mjs <graph name> [project file] < inputs.json');
  process.exit(2);
}
if (!process.env.OPENAI_API_KEY) {
  console.error('OPENAI_API_KEY is not set');
  process.exit(2);
}

try {
  const inputs = JSON.parse((await readStdin()) || '{}');
  const outputs = await runGraphInFile(project, {
    graph,
    inputs,
    openAiKey: process.env.OPENAI_API_KEY,
  });
  // Rivet returns typed values ({ type, value }); Python only needs the values.
  const plain = Object.fromEntries(Object.entries(outputs).map(([name, out]) => [name, out?.value ?? null]));
  process.stdout.write(JSON.stringify(plain));
} catch (error) {
  console.error(error?.stack ?? String(error));
  process.exit(1);
}
