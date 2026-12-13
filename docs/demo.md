# The demo, with nothing invented

- **The fleet** is whatever is connected: the team's machines and, if it works, a free Colab T4. Their chips, memory and speeds are whatever the agent finds and measures.
- **The partners** are real people. A teammate, a judge or someone at the next table is added on the desk under their own name and opens their own link.
- **The request** is typed by that person, about something they would really want run. If Monica sends a real request with the names removed, use that. Do not write a customer for them.
- **The jobs are real.** Approving a deal loads a real model on the chosen machine, and "Try it" gets a real answer from it. (Not built yet.)
- **The Lightning part** uses only what Lightning publishes: its chips and list prices. It sizes a request and prices it. It makes no claim about what Lightning has free.

## The worked example is a calculation, not data

It exists to test the math and to explain the method in the pitch. It never appears in the product as a customer.

- Need: an 8 billion parameter open model, about 20 people using it at the same moment, conversations of about 4,000 tokens.
- Model at 16-bit: 8 x 2 x 1.2 = 19.2 GB. Twenty conversations of 4,000 tokens: 10.5 GB.
- Result: 29.7 GB at 16-bit. Does not fit a 24 GB chip. Fits a 48 GB chip at 62% full.
- At 8-bit it is 20.1 GB and fits a 24 GB chip at 84% full.

These numbers are tests in `api/tests/test_memory.py`.

## Adding a machine

```
python tools/agent.py --server <the server's address> --name "Tin's machine"
```

It needs only Python 3.9 or later. Ctrl-C takes the machine off the board.
