# The demo story

One story is used on every screen so the numbers always agree.

- **Partner:** Partner C (sample), an integrator. The name is invented.
- **Their customer:** an insurance company with 5,000 employees that wants an internal chatbot for HR and IT questions.
- **The need:** an 8 billion parameter open model, about 20 people using it at the same moment, conversations of about 4,000 tokens.
- **Start:** January 11, 2027, for 26 weeks.

## The pasted request (example one, exact text)

> Hi, our client is a 5,000 person insurance company. They want an internal chatbot for HR and IT questions, running on an open 8B model. We expect around 20 people using it at the same time at the busiest point, and conversations get long, maybe 4,000 tokens. It needs to feel responsive. They want to start in January and commit for six months. What should we quote them?

## Expected memory result

- Model at 16-bit: 8 x 2 x 1.2 = 19.2 GB
- 20 conversations of 4,000 tokens: 10.5 GB
- Total: 29.7 GB. Does not fit an L4. Fits an L40S at 62% full.
- At 8-bit: 20.1 GB, fits an L4 at 84% full.

These six numbers are tests in `api/tests/test_memory.py`.

## Placeholder numbers still in the fake files

Until the optimizer and the counts are real, `web/src/fake/` shows: one L40S recommended
at the public list price ($3.54 an hour, $2,549 a month), an A100 as the cheaper option
that is not free until January 19, and one H100 as the common default ($3,924 a month).
The prices are published. The speeds and the free counts in those files are placeholders.
