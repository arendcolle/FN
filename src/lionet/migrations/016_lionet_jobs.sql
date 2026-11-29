-- Job rows are named after the command that ran them, which is now lionet-<name> instead of fn-<name>.
UPDATE searches SET question = 'lionet-' || substr(question, 4) WHERE kind = 'job' AND question GLOB 'fn-*';
