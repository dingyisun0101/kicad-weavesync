# WeaveSync

*Route together. Reduce skew.*

WeaveSync is a planned [KiCad](https://www.kicad.org/) PCB Editor plugin for
routing adjacent traces across the fiberglass weave of a circuit board. Its
goal is to reduce propagation skew while keeping the traces together.

**Project status** — The [implementation plan](docs/implementation-plan.md)
is open for review. There is no installable plugin yet.

## How it will work

1. Select a trace in a differential pair or bus. WeaveSync finds the
   neighboring traces and highlights the spans where they run in parallel.
2. Choose a signal profile or enter an effective frequency. The board's
   material profile supplies the weave pitch and orientation for each layer.
3. Preview a shared zigzag, inspect the gaps and added length for each trace,
   then apply the group as one undoable edit.

Only spans shared by at least two adjacent traces are eligible. If one member
cannot fit, the whole proposed edit stays off the board.

## Why route the group together?

Two traces of equal length can experience different propagation delays when
one runs along a glass yarn and the other runs through resin. Angled routing
helps each trace sample both materials. WeaveSync will build one common path
and offset the traces perpendicular to it to preserve spacing through turns.

See [Altera AN 528, Figure 14](https://docs.altera.com/api/khub/documents/nJxHAiCEO5vHsSh63C27Qw/content#page=17)
and [AMD XAPP1392 on intra-pair skew](https://docs.amd.com/r/en-US/xapp1392-pcb-chan-design-guidelines/Intra-pair-Trace-Length-Matching).

## License

[MIT](LICENSE)
