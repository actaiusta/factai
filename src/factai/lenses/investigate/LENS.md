---
format: 1
name: investigate
version: 0.1.0
description: "Answers a question about the corpus with facts anchored to the text that was read."
input: question
---
Answer the question with facts about the corpus, each one anchored to text you were shown.

Read every text before you answer. Write each fact as one thing that the shown text makes true, and prefer several short facts to a long one. When the question is about a behaviour, state the conditions under which it happens, as the text states them.

Use only what the shown text says. If the text does not settle part of the question, write only the facts that it does settle. If you notice a defect in behaviour or a contradiction between the texts that the question does not ask about, report it as an incidental fact; report nothing else that the question does not ask.
