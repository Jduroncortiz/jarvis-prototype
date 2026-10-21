"""Bounded speech Markdown subset. Unclosed constructs never become speech."""
import re
import string

from jarvis.voice.base import VoiceError

FENCE = re.compile(r' {0,3}(`{3,}|~{3,})[^\n]*(?:\n|$)')
INDENT = re.compile(r'(?: {4}|\t)[^\n]*(?:\n|$)')
PREFIX = re.compile(r' {0,3}(?:#{1,6}[ \t]+|>[ \t]?|[-+*][ \t]+)')
BACKTICKS = re.compile(r'`+')
RUNS = {c:re.compile(re.escape(c)+r'+') for c in '*_~'}


class SpeechMarkdown:
    def __init__(self, text, final):
        if len(text) > 65536:
            raise VoiceError('voice_text_limit', 413)
        self.text, self.final, self.at, self.incomplete = text, final, 0, False

    def read(self, stop=None, depth=0):
        if depth > 16:
            raise VoiceError('voice_markdown_limit', 413)
        text, out = self.text, []
        while self.at < len(text):
            at, char = self.at, text[self.at]
            if stop and text.startswith(stop, at):
                end = at+len(stop)
                if stop[0] not in '*_~' or end == len(text) or text[end] != stop[0]:
                    self.at = end
                    return ''.join(out), True
            if char == '\\':
                if at+1 == len(text):
                    break
                if text[at+1] in string.punctuation:
                    out.append(text[at+1]); self.at += 2
                    continue
            if at == 0 or text[at-1] == '\n':
                fence = FENCE.match(text, at)
                if fence:
                    marker = fence[1]
                    closing = re.compile(r'(?m)^ {0,3}'+re.escape(marker[0])+'{'+str(len(marker))+r',}[ \t]*(?:\n|$)')
                    end = closing.search(text, fence.end())
                    if end is None or (end.end() == len(text) and not self.final and not text.endswith('\n')):
                        break
                    self.at = end.end(); out.append(' ')
                    continue
                indent = INDENT.match(text, at)
                if indent:
                    self.at = indent.end(); out.append(' ')
                    continue
                prefix = PREFIX.match(text, at)
                if prefix:
                    self.at = prefix.end()
                    continue
                # A partial tilde fence may grow on the next update.
                if not self.final and len(text)-at <= 9 and re.fullmatch(r' {0,3}~{1,2}', text[at:]):
                    break
                if not self.final and len(text)-at <= 9 and re.fullmatch(r' {0,3}(?:#{1,6}|[-+])', text[at:]):
                    break
            if char == '`':
                run = BACKTICKS.match(text, at)[0]
                end = None
                for match in BACKTICKS.finditer(text, at+len(run)):
                    if match[0] == run:
                        end = match.end()
                        break
                if end is None:
                    break
                # Closing run at a chunk edge can still grow into a different run.
                if end == len(text) and not self.final:
                    break
                self.at = end
                continue
            if text.startswith('[[', at):
                end = text.find(']]', at+2)
                if end < 0:
                    break
                self.at = end+2
                continue
            image = text.startswith('![', at)
            if char == '!' and at+1 == len(text) and not self.final:
                break
            if char == '[' or image:
                self.at += 2 if image else 1
                label, closed = self.read(']', depth+1)
                if not closed:
                    return ''.join(out), False
                if self.at == len(text) and not self.final:
                    break
                if text.startswith('(', self.at):
                    self.at += 1
                    nesting, quote = 1, None
                    while self.at < len(text) and nesting:
                        c = text[self.at]; self.at += 1
                        if c == '\\' and self.at < len(text):
                            self.at += 1
                        elif quote:
                            if c == quote:quote = None
                        elif c in '\"\'' and self.at > 1 and text[self.at-2].isspace():
                            quote = c
                        elif c == '(':
                            nesting += 1
                        elif c == ')':
                            nesting -= 1
                        if nesting > 16:
                            raise VoiceError('voice_markdown_limit', 413)
                    if nesting:
                        self.incomplete = True
                        break
                elif text.startswith(('[', ':'), self.at):
                    raise VoiceError('voice_markdown_unsupported', 400)
                if not image:
                    out.append(label)
                continue
            if char in '*_~':
                run = RUNS[char].match(text, at)[0]
                after = at+len(run)
                if (char == '~' and len(run) == 1) or (at and after < len(text) and text[at-1].isalnum() and text[after].isalnum()):
                    out.append(run); self.at = after
                    continue
                self.at = after
                inner, closed = self.read(run, depth+1)
                if not closed:
                    return ''.join(out), False
                if self.at == len(text) and not self.final:
                    break
                out.append(inner)
                continue
            if not self.final and len(text)-at < 9 and any(scheme.startswith(text[at:]) for scheme in ('http://', 'https://', '<http://', '<https://')):
                break
            if text.startswith(('https://', 'http://'), at):
                while self.at < len(text) and not text[self.at].isspace():
                    self.at += 1
                continue
            if char == '<' and text.startswith(('<http://', '<https://'), at):
                end = text.find('>', at+1)
                if end < 0:
                    break
                self.at = end+1
                continue
            if char == '<' and at+1 < len(text) and (text[at+1].isalpha() or text[at+1] in '!/'):
                raise VoiceError('voice_markdown_unsupported', 400)
            out.append(char); self.at += 1
        if self.at < len(text) or stop:
            self.incomplete = True
        return ''.join(out), False


def speech_markdown(text, final=True):
    parser = SpeechMarkdown(text, final)
    result, _ = parser.read()
    if final and parser.incomplete:
        raise VoiceError('voice_markdown_incomplete', 409)
    return result
