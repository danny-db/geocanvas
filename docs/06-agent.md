# 6. Work with the agent

[← Coordinate systems and units](05-coordinate-systems.md) · [User guide](README.md) · Next: [Save, write tables and export SQL →](07-save-write-export.md)

The agent builds workflows from a question in plain English. It works on the same canvas as you, with the same transformers, and it runs and checks its work before it answers.

![The agent after building a workflow that counts fatal crashes per SA2, with its answer in the chat and the map shaded](images/guide/agent.webp)
*Asked to "count the fatal crashes inside each Victorian SA2, then map them", the agent added two Read Tables and a Spatial Join, previewed the result, and shaded the map.*

## Ask a question
1. Type your question in the box at the bottom right, or click one of the examples.
2. Press ++enter++ to send. (++shift+enter++ starts a new line.)
3. Watch it work. Each step it takes appears in the chat with a tick: editing the canvas, previewing a port, counting the ports.
4. Read its answer: what the workflow does, and what it checked.

Good questions name the data and the result you want:
- *Count the fatal crashes inside each Victorian SA2, then map them.*
- *Find crash hotspots in the City of Melbourne on a resolution 9 H3 grid.*
- *Which Melbourne localities have the most crashes within 30 m of a road?*
- *Buffer Swanston Street by 100 m and keep the crashes inside the buffer.*

It can also extend a workflow you started: build the first steps by hand, then ask for the rest.

## While it works
- **The canvas is read-only for you** while the agent holds it, so the two of you never edit at once. A banner above the canvas says so.
- **Stop** hands the canvas back at any time.
- **The agent runs queries as you**, on your SQL warehouse, so it sees exactly the data you can see.

## Before it answers, it checks
The agent can't finish until it has previewed every result port since its last change. The green line under its answer, **Checked: every result was previewed after the last change**, confirms it did. Its answer quotes what it saw, such as row counts, so you can judge whether the result is plausible.

## Undo the agent's turn
**Undo agent turn**, at the top of the chat, puts the canvas back exactly as it was before the agent started, in one step. **Redo** on the canvas brings its work back.

## It never writes on its own
The agent doesn't add [Write Table](transformers/write_table.md) unless you ask for one. If you do ask it to write a table, it asks for your approval first, and nothing is written until you agree.

## Good to know
- **It's an AI model.** Check its work the way you'd check a colleague's: look at the counts and the map, open the settings of each step, and ask a follow-up question if something looks wrong.
- **Follow-up questions** continue the same conversation and the same workflow, so *now only the fatal ones at night* works.
- **It can ask you a question** when a request is ambiguous in a way that changes the result.
- The model it uses is shown at the top of the chat, next to **Agent**.
