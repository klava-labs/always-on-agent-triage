# Answers that vanish

Guards between the model and the chat can eat good answers. The person sees fragments, long waits or nothing, and blames the provider.

## Check

Compare three things for one bad turn: what the model returned, what was sent, and how many model calls the turn took. More than one call for a plain answer means something rejected the first.

## Guards against false claims

We had one that erased an answer when the model claimed work but had called no tools. It also caught ordinary conversation. Each answer was thrown away and requested up to three more times, which took 150 to 700 seconds. It should act only when the text really claims finished work, and it should flag rather than delete.

## Silence as a word

In a group chat an agent told to write PASS when it has nothing to say will sooner or later send PASS plus something else, and the filter that compares the whole message lets it through. Do not wake the model for messages that are not addressed to it. If you must use a control word, let the program act on a structured field, not on text.

## Test

Build the test from real lines that failed. Our suite was green 43 out of 43 because it checked a copy of the code and only the clean case.
