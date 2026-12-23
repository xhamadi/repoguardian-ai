# RepoGuardian AI report

- Generated: 2026-12-23T11:43:30.745485+00:00 by RepoGuardian AI 0.1.0

## Repository: bottle

- Source: github · Imported: 2026-12-23T11:34:49.105458+00:00
- Files: 59 (568492 bytes) · Primary language: Python
- Skipped at import: disallowed_extension ×161

## Scan

- ID: `48f8a1862735408db34fc6c638282b2b` · Status: **completed**
- Started: 2026-12-23T11:34:50.233562+00:00 · Finished: 2026-12-23T11:34:55.368828+00:00 · Duration: 5139 ms
- Python files found: 30 · Findings: 96
- Configuration: `{'analyzers': \['ruff', 'bandit', 'rg-ast'\], 'ignore\_inline\_suppressions': True, 'tool\_timeout\_s': 120.0, 'max\_findings': 5000}`

| Analyser | Status | Version | Files analysed | Findings | Note |
|---|---|---|---|---|---|
| ruff | ok | 0.17.8 | 30 of 30 | 72 |  |
| bandit | ok | 1.9.4 | 30 of 30 | 18 |  |
| rg-ast | ok | 1 | 30 of 30 | 6 |  |

## Summary

| Severity | Count |
|---|---|
| high | 4 |
| medium | 7 |
| low | 80 |
| info | 5 |

Most affected files:

- bottle.py — 41
- test/test\_wsgi.py — 9
- test/test\_plugins.py — 6
- test/test\_jinja2.py — 5
- test/\_\_init\_\_.py — 4
- test/test\_outputfilter.py — 4
- test/test\_fileupload.py — 3
- test/test\_mako.py — 3
- test/test\_multipart.py — 3
- test/test\_router.py — 3

## Review summary

_Generated from stored data by fixed rules, not by an AI model._

- Outstanding: 3 unresolved high-severity finding(s).
- Outstanding: 3 unresolved medium-severity finding(s).
- Unverified: Approved proposal f8aa4abb for bottle.py has not been executed or tested.
- Verified results: none. No automated verification (tests or sandboxed execution) was performed.

## Findings (96)

### 1. [high] B324 — bottle.py:2803

- Tool: bandit · Review status: false_positive · Confidence: high
- Severity basis: Bandit native issue\_severity
- Use of weak SHA1 hash for security. Consider usedforsecurity=False
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b324\_hashlib.html

```python

    if etag is None:
        etag = '"%s"' % hashlib.sha1(tob('%d:%d:%d:%d:%s' % (
            stats.st_dev, stats.st_ino, stats.st_mtime, clen, filename
        ))).hexdigest()
```

### 2. [high] B412 — bottle.py:3427

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Consider possible security implications associated with CGIHandler module.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_imports.html\#b412-import-httpoxy

```python

    def run(self, handler):  # pragma: no cover
        from wsgiref.handlers import CGIHandler

        def fixed_environ(environ, start_response):
```

### 3. [high] B412 — bottle.py:3433

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Consider possible security implications associated with wsgiref.handlers.CGIHandler module.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_imports.html\#b412-import-httpoxy

```python
            return handler(environ, start_response)

        CGIHandler().run(fixed_environ)


```

### 4. [high] B701 — bottle.py:4110

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- By default, jinja2 sets autoescape to False. Consider using autoescape=True or use the select\_autoescape function to mitigate XSS vulnerabilities.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b701\_jinja2\_autoescape\_false.html

```python
    def prepare(self, filters=None, tests=None, globals={}, **kwargs):
        from jinja2 import Environment, FunctionLoader
        self.env = Environment(loader=FunctionLoader(self.loader), **kwargs)
        if filters: self.env.filters.update(filters)
        if tests: self.env.tests.update(tests)
```

### 5. [medium] B301 — bottle.py:1184

- Tool: bandit · Review status: accepted_risk · Confidence: high
- Severity basis: Bandit native issue\_severity
- Pickle and modules that wrap it can be unsafe when used to deserialize untrusted data, possible security issue.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_calls.html\#b301-pickle

```python
                hash = hmac.new(tob(secret), msg, digestmod=digestmod).digest()
                if _lscmp(sig, base64.b64encode(hash)):
                    dst = pickle.loads(base64.b64decode(msg))
                    if dst and dst[0] == key:
                        return dst[1]
```

### 6. [medium] B301 — bottle.py:3019

- Tool: bandit · Review status: accepted_risk · Confidence: high
- Severity basis: Bandit native issue\_severity
- Pickle and modules that wrap it can be unsafe when used to deserialize untrusted data, possible security issue.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_calls.html\#b301-pickle

```python
        hashed = hmac.new(tob(key), msg, digestmod=digestmod).digest()
        if _lscmp(sig[1:], base64.b64encode(hashed)):
            return pickle.loads(base64.b64decode(msg))
    return None

```

### 7. [medium] B307 — bottle.py:3802

- Tool: bandit · Review status: accepted_risk · Confidence: high
- Severity basis: Bandit native issue\_severity
- Use of possibly insecure function - consider using safer ast.literal\_eval.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_calls.html\#b307-eval

```python
    package_name = module.split('.')[0]
    namespace[package_name] = sys.modules[package_name]
    return eval('%s.%s' % (module, target), namespace)


```

### 8. [medium] B702 — bottle.py:4072

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Mako templates allow HTML/JS rendering by default and are inherently open to XSS attacks. Ensure variables in all templates are properly sanitized via the 'n', 'h' or 'x' flags (depending on context). For example, to HTML escape the variable 'data' do ${ data \|h }.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b702\_use\_of\_mako\_templates.html

```python
        lookup = TemplateLookup(directories=self.lookup, **options)
        if self.source:
            self.tpl = Template(self.source, lookup=lookup, **options)
        else:
            self.tpl = Template(uri=self.name,
```

### 9. [medium] B702 — bottle.py:4074

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Mako templates allow HTML/JS rendering by default and are inherently open to XSS attacks. Ensure variables in all templates are properly sanitized via the 'n', 'h' or 'x' flags (depending on context). For example, to HTML escape the variable 'data' do ${ data \|h }.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b702\_use\_of\_mako\_templates.html

```python
            self.tpl = Template(self.source, lookup=lookup, **options)
        else:
            self.tpl = Template(uri=self.name,
                                filename=self.filename,
                                lookup=lookup, **options)
```

### 10. [medium] B102 — bottle.py:4193

- Tool: bandit · Review status: accepted_risk · Confidence: high
- Severity basis: Bandit native issue\_severity
- Use of exec detected.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b102\_exec\_used.html

```python
            'defined': env.__contains__
        })
        exec(self.co, env)
        if env.get('_rebase'):
            subtpl, rargs = env.pop('_rebase')
```

### 11. [medium] B307 — test/test\_route.py:68

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Use of possibly insecure function - consider using safer ast.literal\_eval.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_calls.html\#b307-eval

```python
    def test_callback_inspection_newsig(self):
        env = {}
        eval(compile('def foo(a, *, b=5): pass', '<foo>', 'exec'), env, env)
        route = bottle.Route(bottle.Bottle(), None, None, env['foo'])
        self.assertEqual(set(route.get_callback_args()), set(['a', 'b']))
```

### 12. [low] B403 — bottle.py:94

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Consider possible security implications associated with pickle module.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_imports.html\#b403-import-pickle

```python
from collections.abc import MutableMapping as DictMixin
from types import ModuleType as new_module
import pickle
from io import BytesIO
import configparser
```

### 13. [low] B004 — bottle.py:102

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Using \`hasattr(x, "\_\_call\_\_")\` to test if x is callable is unreliable. Use \`callable(x)\` for consistent results.
- Reference: https://docs.astral.sh/ruff/rules/unreliable-callable-check

```python

json_loads = lambda s: json_lds(touni(s))
callable = lambda x: hasattr(x, '__call__')
_UNSET = object()

```

### 14. [low] B904 — bottle.py:366

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
            re_match = re_pattern.match
        except re.error as e:
            raise RouteSyntaxError("Could not add Route: %s (%s)" % (rule, e))

        if filters:
```

### 15. [low] B904 — bottle.py:376

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
                        url_args[name] = wildcard_filter(url_args[name])
                    except ValueError:
                        raise HTTPError(400, 'Path has wrong format.')
                for key in anons:
                    del url_args[key]
```

### 16. [low] B904 — bottle.py:428

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
            return url if not query else url + '?' + urlencode(query, doseq=True)
        except KeyError as E:
            raise RouteBuildError('Missing URL argument: %r' % E.args[0])

    def match(self, environ):
```

### 17. [low] B007 — bottle.py:454

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Loop control variable \`rules\` not used within loop body
- Reference: https://docs.astral.sh/ruff/rules/unused-loop-control-variable

```python
                allowed.add(method)
        for method in set(self.dyna_regexes) - allowed - nocheck:
            for combined, rules in self.dyna_regexes[method]:
                match = combined(path)
                if match:
```

### 18. [low] B018 — bottle.py:509

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Found useless expression. Either assign it to a variable or remove it.
- Reference: https://docs.astral.sh/ruff/rules/useless-expression

```python
    def prepare(self):
        """ Do all on-demand work immediately (useful for debugging)."""
        self.call

    def all_plugins(self):
```

### 19. [low] B004 — bottle.py:549

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Using \`hasattr(x, "\_\_call\_\_")\` to test if x is callable is unreliable. Use \`callable(x)\` for consistent results.
- Reference: https://docs.astral.sh/ruff/rules/unreliable-callable-check

```python
                     " from a nonlocal scope.")
                cells_values = (cell.cell_contents for cell in func.__closure__)
                isfunc = lambda x: isinstance(x, FunctionType) or hasattr(x, '__call__')
                func = next(filter(isfunc, cells_values), func)
            else:
```

### 20. [low] B904 — bottle.py:1253

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
                return json_loads(b)
            except (ValueError, TypeError) as err:
                raise HTTPError(400, 'Invalid JSON', exception=err)
        return None

```

### 21. [low] B904 — bottle.py:1279

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
                maxread = int(size.strip(), 16)
            except ValueError:
                raise err
            if maxread == 0: break
            buff = bs
```

### 22. [low] B904 — bottle.py:1540

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
            return var.__get__(self) if hasattr(var, '__get__') else var
        except KeyError:
            raise AttributeError('Attribute %r not defined.' % name)

    def __setattr__(self, name, value):
```

### 23. [low] B904 — bottle.py:1554

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
            del self.environ['bottle.request.ext.%s' % name]
        except KeyError:
            raise AttributeError("Attribute not defined: %s" % name)


```

### 24. [low] B101 — bottle.py:1639

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Use of assert detected. The enclosed code will be removed when compiling to optimised byte code.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b101\_assert\_used.html

```python
        """ Returns a copy of self. """
        cls = cls or BaseResponse
        assert issubclass(cls, BaseResponse)
        copy = cls()
        copy._status = self._status
```

### 25. [low] B904 — bottle.py:1863

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
            return ls.var
        except AttributeError:
            raise RuntimeError("Request context not initialized.")

    def fset(_, value):
```

### 26. [low] B110 — bottle.py:2108

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Try, Except, Pass detected.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b110\_try\_except\_pass.html

```python
            val = self.dict[key][index]
            return type(val) if type else val
        except Exception:
            pass
        return default
```

### 27. [low] B110 — bottle.py:2538

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Try, Except, Pass detected.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b110\_try\_except\_pass.html

```python
        if hasattr(obj, 'close'):
            obj.close()
    except Exception:
        pass

```

### 28. [low] B026 — bottle.py:2625

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Star-arg unpacking after a keyword argument is strongly discouraged
- Reference: https://docs.astral.sh/ruff/rules/star-arg-after-keyword

```python
        fname = self.lookup(name)
        if not fname: raise IOError("Resource %r not found." % name)
        return self.opener(fname, mode=mode, *args, **kwargs)


```

### 29. [low] B905 — bottle.py:2957

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`zip()\` without an explicit \`strict=\` parameter
- Reference: https://docs.astral.sh/ruff/rules/zip-without-explicit-strict

```python
        Runtime is not affected by length of common prefix. """
    return not sum(0 if x == y else 1
                   for x, y in zip(a, b)) and len(a) == len(b)


```

### 30. [low] RG003 — bottle.py:3218

- Tool: rg-ast · Review status: open
- Severity basis: RepoGuardian heuristic threshold (maintainability signal, not a defect)
- Function 'parse' nests control flow 5 levels deep (threshold 4).

```python
                partial = partial[-1:]

    def parse(self):
        """ Return a MultiPart iterator. Can only be called once. """

```

### 31. [low] B007 — bottle.py:3229

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Loop control variable \`nl\` not used within loop body
- Reference: https://docs.astral.sh/ruff/rules/unused-loop-control-variable

```python
        # Consume first boundary. Ignore any preamble, as required by RFC
        # 2046, section 5.1.1.
        for line, nl in lines:
            if line in (separator, terminator):
                break
```

### 32. [low] B009 — bottle.py:3458

- Tool: ruff · Review status: confirmed
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not call \`getattr\` with a constant attribute value. It is not any safer than normal property access.
- Reference: https://docs.astral.sh/ruff/rules/getattr-with-constant

```python

        if ':' in self.host:  # Fix wsgiref for IPv6 addresses.
            if getattr(server_cls, 'address_family') == socket.AF_INET:

                class server_cls(server_cls):
```

### 33. [low] B404 — bottle.py:3851

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Consider possible security implications associated with the subprocess module.
- Reference: https://bandit.readthedocs.io/en/1.9.4/blacklists/blacklist\_imports.html\#b404-import-subprocess

```python
    if NORUN: return
    if reloader and not os.environ.get('BOTTLE_CHILD'):
        import subprocess
        fd, lockfile = tempfile.mkstemp(prefix='bottle.', suffix='.lock')
        environ = os.environ.copy()
```

### 34. [low] B603 — bottle.py:3865

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- subprocess call - check for execution of untrusted input.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b603\_subprocess\_without\_shell\_equals\_true.html

```python
            os.close(fd)  # We never write to this file
            while os.path.exists(lockfile):
                p = subprocess.Popen(args, env=environ)
                while p.poll() is None:
                    os.utime(lockfile, None)  # Tell child we are still alive
```

### 35. [low] B006 — bottle.py:4108

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not use mutable data structures for parameter defaults
- Reference: https://docs.astral.sh/ruff/rules/mutable-parameter-default

```python

class Jinja2Template(BaseTemplate):
    def prepare(self, filters=None, tests=None, globals={}, **kwargs):
        from jinja2 import Environment, FunctionLoader
        self.env = Environment(loader=FunctionLoader(self.loader), **kwargs)
```

### 36. [low] B904 — bottle.py:4162

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
            source, encoding = touni(source), 'utf8'
        except UnicodeError:
            raise depr(0, 11, 'Unsupported template encodings.', 'Use utf-8 for templates.')
        parser = StplParser(source, encoding=encoding, syntax=self.syntax)
        code = parser.translate()
```

### 37. [low] B905 — bottle.py:4283

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`zip()\` without an explicit \`strict=\` parameter
- Reference: https://docs.astral.sh/ruff/rules/zip-without-explicit-strict

```python
            names = 'block_start block_close line_start inline_start inline_end'
            etokens = map(re.escape, self._tokens)
            pattern_vars = dict(zip(names.split(), etokens))
            patterns = (self._re_split, self._re_tok, self._re_inl)
            patterns = [re.compile(p % pattern_vars) for p in patterns]
```

### 38. [low] F401 — test/\_\_init\_\_.py:2

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`.tools.chdir\` imported but unused; consider removing, adding to \`\_\_all\_\_\`, or using a redundant alias
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
from __future__ import with_statement
from .tools import chdir
import unittest
import sys, os
```

### 39. [low] F401 — test/\_\_init\_\_.py:3

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`unittest\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
from __future__ import with_statement
from .tools import chdir
import unittest
import sys, os

```

### 40. [low] F401 — test/\_\_init\_\_.py:4

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`os\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
from .tools import chdir
import unittest
import sys, os

try:
```

### 41. [low] F401 — test/\_\_init\_\_.py:4

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`sys\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
from .tools import chdir
import unittest
import sys, os

try:
```

### 42. [low] B018 — test/test\_environ.py:217

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Found useless expression. Either assign it to a variable or remove it.
- Reference: https://docs.astral.sh/ruff/rules/useless-expression

```python
        request = BaseRequest(e)
        self.assertEqual(sq, request.body.read())
        request.POST # This caused a body.close() with Python 3.x
        self.assertEqual(sq, request.body.read())

```

### 43. [low] F401 — test/test\_fileupload.py:5

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`sys\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

import unittest
import sys, os.path
import bottle
from bottle import FileUpload, BytesIO, tob
```

### 44. [low] F401 — test/test\_fileupload.py:6

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
import unittest
import sys, os.path
import bottle
from bottle import FileUpload, BytesIO, tob
import tempfile
```

### 45. [low] F401 — test/test\_fileupload.py:7

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.tob\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
import sys, os.path
import bottle
from bottle import FileUpload, BytesIO, tob
import tempfile

```

### 46. [low] F401 — test/test\_formsdict.py:5

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.touni\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

import unittest
from bottle import FormsDict, touni, tob

class TestFormsDict(unittest.TestCase):
```

### 47. [low] F401 — test/test\_formsdict.py:5

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.tob\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

import unittest
from bottle import FormsDict, touni, tob

class TestFormsDict(unittest.TestCase):
```

### 48. [low] F841 — test/test\_importhook.py:25

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`mod\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python

    def test_data_import(self):
        mod = self.make_module('bottle_test', item='value')
        from bottle.ext.test import item
        self.assertEqual(item, 'value')
```

### 49. [low] F401 — test/test\_importhook.py:32

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.ext.doesnotexist\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
        ''' Test a simple static page with this server adapter. '''
        def test():
            import bottle.ext.doesnotexist
        self.assertRaises(ImportError, test)

```

### 50. [low] B017 — test/test\_jinja2.py:29

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not assert blind exception: \`Exception\`
- Reference: https://docs.astral.sh/ruff/rules/assert-raises-exception-or-base-exception

```python
    def test_notfound(self):
        """ Templates: Unavailable templates"""
        self.assertRaises(Exception, Jinja2Template, name="abcdef", lookup=['./views/'])

    def test_error(self):
```

### 51. [low] B017 — test/test\_jinja2.py:33

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not assert blind exception: \`Exception\`
- Reference: https://docs.astral.sh/ruff/rules/assert-raises-exception-or-base-exception

```python
    def test_error(self):
        """ Templates: Exceptions"""
        self.assertRaises(Exception, Jinja2Template, '{% for badsyntax')

    def test_inherit(self):
```

### 52. [low] F401 — test/test\_jinja2.py:43

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.jinja2\_template\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
    def test_custom_filters(self):
        """Templates: jinja2 custom filters """
        from bottle import jinja2_template as template
        settings = dict(filters = {"star": lambda var: touni("").join((touni('*'), var, touni('*')))})
        t = Jinja2Template("start {{var|star}} end", **settings)
```

### 53. [low] F401 — test/test\_jinja2.py:50

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.jinja2\_template\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
    def test_custom_tests(self):
        """Templates: jinja2 custom tests """
        from bottle import jinja2_template as template
        TEMPL = touni("{% if var is even %}gerade{% else %}ungerade{% endif %}")
        settings = dict(tests={"even": lambda x: False if x % 2 else True})
```

### 54. [low] F401 — test/test\_jinja2.py:69

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`jinja2\` imported but unused; consider using \`importlib.util.find\_spec\` to test for availability
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

try:
  import jinja2
except ImportError:
  warn("No Jinja2 template support. Skipping tests.")
```

### 55. [low] B017 — test/test\_mako.py:26

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not assert blind exception: \`Exception\`
- Reference: https://docs.astral.sh/ruff/rules/assert-raises-exception-or-base-exception

```python
    def test_notfound(self):
        """ Templates: Unavailable templates"""
        self.assertRaises(Exception, MakoTemplate, lookup=['./views/'], name="abcdef")

    def test_error(self):
```

### 56. [low] B017 — test/test\_mako.py:30

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not assert blind exception: \`Exception\`
- Reference: https://docs.astral.sh/ruff/rules/assert-raises-exception-or-base-exception

```python
    def test_error(self):
        """ Templates: Exceptions"""
        self.assertRaises(Exception, MakoTemplate, '%for badsyntax')

    def test_inherit(self):
```

### 57. [low] F401 — test/test\_mako.py:54

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`mako\` imported but unused; consider using \`importlib.util.find\_spec\` to test for availability
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

try:
  import mako
except ImportError:
  warn("No Mako template support. Skipping tests.")
```

### 58. [low] F841 — test/test\_mount.py:70

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`status\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python

    def test_mount_wsgi(self):
        status = {}
        def app(environ, start_response):
            start_response('200 OK', [('X-Test', 'WSGI')])
```

### 59. [low] F841 — test/test\_mount.py:91

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`status\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python

    def test_mount_wsgi_ctype_bug(self):
        status = {}
        def app(environ, start_response):
            start_response('200 OK', [('Content-Type', 'test/test')])
```

### 60. [low] F401 — test/test\_multipart.py:4

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`os.path\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
import unittest
import base64
import sys, os.path, tempfile
from io import BytesIO

```

### 61. [low] F401 — test/test\_multipart.py:4

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`sys\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
import unittest
import base64
import sys, os.path, tempfile
from io import BytesIO

```

### 62. [low] F401 — test/test\_multipart.py:4

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`tempfile\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
import unittest
import base64
import sys, os.path, tempfile
from io import BytesIO

```

### 63. [low] F401 — test/test\_oorouting.py:14

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.BaseRequest\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
__author__ = 'atc'

from bottle import Bottle, request, tob, BaseRequest


```

### 64. [low] F401 — test/test\_outputfilter.py:7

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`.tools.warn\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
import bottle
from bottle import tob, touni
from .tools import ServerTestBase, tobs, warn

USING_UJSON = True
```

### 65. [low] F401 — test/test\_outputfilter.py:12

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`ujson\` imported but unused; consider using \`importlib.util.find\_spec\` to test for availability
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

try:
    import ujson
except ImportError:
    USING_UJSON = False
```

### 66. [low] F811 — test/test\_outputfilter.py:73

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Redefinition of unused \`test5\` from line 67: \`test5\` redefined here
- Reference: https://docs.astral.sh/ruff/rules/redefined-while-unused

```python

        @self.app.route('/')
        def test5():
            bottle.response.content_type='text/html'
            return touni('äöüß')
```

### 67. [low] B023 — test/test\_outputfilter.py:202

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Function definition does not bind loop variable \`test\_iter\`
- Reference: https://docs.astral.sh/ruff/rules/function-uses-loop-variable

```python
        for test_iter in (byte_iter, unicode_iter):
            @self.app.route('/')
            def test(): return test_iter
            self.assertInBody('abcdef')
            self.assertTrue(byte_iter.closed)
```

### 68. [low] F401 — test/test\_plugins.py:2

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`unittest\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
# -*- coding: utf-8 -*-
import unittest
from . import tools

```

### 69. [low] F401 — test/test\_plugins.py:5

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`bottle.HTTPError\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python
from . import tools

from bottle import HTTPResponse, HTTPError, json_dumps


```

### 70. [low] F841 — test/test\_plugins.py:76

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`plugin\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python

    def test_uninstall_all(self):
        plugin = self.app.install(MyPlugin())
        plugin2 = self.app.install(MyPlugin())
        self.app.uninstall(True)
```

### 71. [low] F841 — test/test\_plugins.py:77

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`plugin2\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python
    def test_uninstall_all(self):
        plugin = self.app.install(MyPlugin())
        plugin2 = self.app.install(MyPlugin())
        self.app.uninstall(True)
        self.assertFalse(self.app.plugins)
```

### 72. [low] B026 — test/test\_plugins.py:178

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Star-arg unpacking after a keyword argument is strongly discouraged
- Reference: https://docs.astral.sh/ruff/rules/star-arg-after-keyword

```python
        def plugin(func):
            def wrapper(*a, **ka):
                return func(test='me', *a, **ka) + '; tail'
            return wrapper
        self.app.install(plugin)
```

### 73. [low] B026 — test/test\_plugins.py:188

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Star-arg unpacking after a keyword argument is strongly discouraged
- Reference: https://docs.astral.sh/ruff/rules/star-arg-after-keyword

```python
            def apply(self, func, route):
                def wrapper(*a, **ka):
                    return func(test=route.config['test'], *a, **ka) + '; tail'
                return wrapper
            def __call__(self, func):
```

### 74. [low] F841 — test/test\_router.py:15

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`r\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python
    
    def add(self, path, target, method='GET', **ka):
        with warnings.catch_warnings() as r:
            warnings.simplefilter("ignore")
            self.r.add(path, method, target, **ka)
```

### 75. [low] B017 — test/test\_router.py:97

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not assert blind exception: \`Exception\`
- Reference: https://docs.astral.sh/ruff/rules/assert-raises-exception-or-base-exception

```python

    def testErrorInPattern(self):
        self.assertRaises(Exception, self.assertMatches, '/:bug#(#/', '/foo/')
        self.assertRaises(Exception, self.assertMatches, '/<:re:(>/', '/foo/')

```

### 76. [low] B017 — test/test\_router.py:98

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not assert blind exception: \`Exception\`
- Reference: https://docs.astral.sh/ruff/rules/assert-raises-exception-or-base-exception

```python
    def testErrorInPattern(self):
        self.assertRaises(Exception, self.assertMatches, '/:bug#(#/', '/foo/')
        self.assertRaises(Exception, self.assertMatches, '/<:re:(>/', '/foo/')

    def testBuild(self):
```

### 77. [low] F841 — test/test\_sendfile.py:51

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`b\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python
        e = dict()
        wsgiref.util.setup_testing_defaults(e)
        b = Bottle()
        request.bind(e)
        response.bind()
```

### 78. [low] F841 — test/test\_stpl.py:50

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`t\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python
    def test_data(self):
        """ Templates: Data representation """
        t = SimpleTemplate('<{{var}}>')
        self.assertRenders('<{{var}}>', '<True>', var=True)
        self.assertRenders('<{{var}}>', '<False>', var=False)
```

### 79. [low] B018 — test/test\_stpl.py:257

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Found useless expression. Either assign it to a variable or remove it.
- Reference: https://docs.astral.sh/ruff/rules/useless-expression

```python
        tpl = SimpleTemplate(source, syntax=syntax)
        try:
            tpl.co
            self.assertEqual(touni(result), tpl.render(*args, **vars))
        except SyntaxError:
```

### 80. [low] B007 — test/test\_wsgi.py:58

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Loop control variable \`v\` not used within loop body
- Reference: https://docs.astral.sh/ruff/rules/unused-loop-control-variable

```python
            bottle.response.set_header(h, 'foo')
        bottle.status = 204
        for h, v in bottle.response.headerlist:
            self.assertFalse(h.lower() in bad, "Header %s not deleted" % h)

```

### 81. [low] B007 — test/test\_wsgi.py:69

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Loop control variable \`v\` not used within loop body
- Reference: https://docs.astral.sh/ruff/rules/unused-loop-control-variable

```python
            bottle.response.set_header(h, 'foo')
        bottle.status = 304
        for h, v in bottle.response.headerlist:
            self.assertFalse(h.lower() in bad, "Header %s not deleted" % h)

```

### 82. [low] F811 — test/test\_wsgi.py:81

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Redefinition of unused \`test2\` from line 75: \`test2\` redefined here
- Reference: https://docs.astral.sh/ruff/rules/redefined-while-unused

```python
        self.assertBody('test', '/any', method='DELETE')
        @bottle.route('/any', method='GET')
        def test2(): return 'test2'
        self.assertBody('test2', '/any', method='GET')
        @bottle.route('/any', method='POST')
```

### 83. [low] F811 — test/test\_wsgi.py:84

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Redefinition of unused \`test2\` from line 81: \`test2\` redefined here
- Reference: https://docs.astral.sh/ruff/rules/redefined-while-unused

```python
        self.assertBody('test2', '/any', method='GET')
        @bottle.route('/any', method='POST')
        def test2(): return 'test3'
        self.assertBody('test3', '/any', method='POST')
        self.assertBody('test', '/any', method='DELETE')
```

### 84. [low] B006 — test/test\_wsgi.py:220

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Do not use mutable data structures for parameter defaults
- Reference: https://docs.astral.sh/ruff/rules/mutable-parameter-default

```python
        super().setUp()

    def closeable(self, body=["OK"]):
        self.closeable = CloseableBody(body)

```

### 85. [low] F811 — test/test\_wsgi.py:331

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Redefinition of unused \`hook\` from line 328: \`hook\` redefined here
- Reference: https://docs.astral.sh/ruff/rules/redefined-while-unused

```python
            bottle.request.environ['hooktest'] = 'before'
        @bottle.hook('after_request')
        def hook(*args, **kwargs):
            bottle.response.headers['X-Hook'] = 'after'
        self.assertBody('before', '/test')
```

### 86. [low] B018 — test/test\_wsgi.py:368

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Found useless expression. Either assign it to a variable or remove it.
- Reference: https://docs.astral.sh/ruff/rules/useless-expression

```python
        def _get():
            called.append("route")
            1/0

        self.urlopen("/")
```

### 87. [low] B018 — test/test\_wsgi.py:380

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Found useless expression. Either assign it to a variable or remove it.
- Reference: https://docs.astral.sh/ruff/rules/useless-expression

```python
        def before_request():
            called.append('before')
            1 / 0

        @bottle.hook('after_request')
```

### 88. [low] F841 — test/test\_wsgi.py:507

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Local variable \`app\` is assigned to but never used
- Reference: https://docs.astral.sh/ruff/rules/unused-variable

```python

    def test_autoroute(self):
        app = bottle.Bottle()
        def a(): pass
        def b(x): pass
```

### 89. [low] F401 — test/tools.py:14

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- \`uuid\` imported but unused
- Reference: https://docs.astral.sh/ruff/rules/unused-import

```python

import mimetypes
import uuid

from bottle import tob, BytesIO
```

### 90. [low] B101 — test/tools.py:63

- Tool: bandit · Review status: open · Confidence: high
- Severity basis: Bandit native issue\_severity
- Use of assert detected. The enclosed code will be removed when compiling to optimised byte code.
- Reference: https://bandit.readthedocs.io/en/1.9.4/plugins/b101\_assert\_used.html

```python
    deprecated = tuple(map(int, deprecated.split('.'))) if deprecated else (99,99)
    removed    = tuple(map(int, removed.split('.')))    if removed    else (99,100)
    assert introduced < deprecated < removed

    def decorator(func):
```

### 91. [low] B904 — test/tools.py:118

- Tool: ruff · Review status: open
- Severity basis: Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic
- Within an \`except\` clause, raise exceptions with \`raise ... from err\` or \`raise ... from None\` to distinguish them from errors in exception handling
- Reference: https://docs.astral.sh/ruff/rules/raise-without-from-inside-except

```python
                    result['body'] += part
                except TypeError:
                    raise TypeError('WSGI app yielded non-byte object %s', type(part))
        finally:
            bottle._try_close(response)
```

### 92. [info] RG002 — bottle.py:472

- Tool: rg-ast · Review status: open
- Severity basis: RepoGuardian heuristic threshold (maintainability signal, not a defect)
- Function '\_\_init\_\_' takes 8 parameters (threshold 7).

```python
    """

    def __init__(self, app, rule, method, callback,
                 name=None,
                 plugins=None,
```

### 93. [info] RG001 — bottle.py:2725

- Tool: rg-ast · Review status: open
- Severity basis: RepoGuardian heuristic threshold (maintainability signal, not a defect)
- Function 'static\_file' is 110 lines long (threshold 100).

```python


def static_file(filename, root,
                mimetype=True,
                download=False,
```

### 94. [info] RG002 — bottle.py:3155

- Tool: rg-ast · Review status: open
- Severity basis: RepoGuardian heuristic threshold (maintainability signal, not a defect)
- Function '\_\_init\_\_' takes 8 parameters (threshold 7).

```python

class _MultipartParser:
    def __init__(
        self,
        stream,
```

### 95. [info] RG002 — bottle.py:3823

- Tool: rg-ast · Review status: open
- Severity basis: RepoGuardian heuristic threshold (maintainability signal, not a defect)
- Function 'run' takes 11 parameters (threshold 7).

```python


def run(app=None,
        server='wsgiref',
        host='127.0.0.1',
```

### 96. [info] RG001 — bottle.py:3823

- Tool: rg-ast · Review status: open
- Severity basis: RepoGuardian heuristic threshold (maintainability signal, not a defect)
- Function 'run' is 107 lines long (threshold 100).

```python


def run(app=None,
        server='wsgiref',
        host='127.0.0.1',
```

## AI explanations

_AI-generated and unverified. It may be wrong. Review it yourself before relying on it._

### Finding `07d7ec8f` (model llama3:latest)

- Explanation: The code uses SHA1 hash for security, which is considered weak. This could lead to potential security risks.
- Potential impact: An attacker could potentially manipulate the ETag value, leading to incorrect caching or content serving.
- Suggested remediation: Consider using a stronger hash function, such as SHA256, and set usedforsecurity=False to avoid weak hashes for security purposes.
- Model's stated limits: The confidence in this assessment is high, as the use of SHA1 for security is widely considered weak.

### Finding `a7f0374a` (model llama3:latest)

- Explanation: The code uses pickle.loads() to deserialize data from an untrusted source, which can be unsafe. This is because pickle can execute arbitrary Python code, allowing an attacker to execute arbitrary code on the system.
- Potential impact: An attacker could potentially execute arbitrary code on the system, leading to a security vulnerability.
- Suggested remediation: Consider using a safer serialization format, such as JSON or MessagePack, instead of pickle. If pickle is necessary, ensure that the data is properly validated and sanitized before deserialization.
- Model's stated limits: The confidence in this finding is medium, as the code does not explicitly use pickle.loads() to deserialize untrusted data. However, the use of pickle.loads() in the context of deserializing data from an untrusted source suggests a potential security vulnerability.

### Finding `c781e150` (model llama3:latest)

- Explanation: The code uses the \`eval\` function to dynamically evaluate a string as Python code. This can be a security risk as it allows arbitrary code execution.
- Potential impact: An attacker could potentially inject malicious code into the system by manipulating the \`target\` variable.
- Suggested remediation: Consider using \`ast.literal\_eval\` instead of \`eval\`, which is safer and more secure. This would limit the types of expressions that can be evaluated.
- Model's stated limits: The code review assistant is confident in the explanation and potential impact, but may not have fully understood the context or nuances of the code.

## Patch proposals

### bottle.py — approved (manual)

- Verification: **not_verified**. Validation checks are structural only.

```diff
--- a/bottle.py
+++ b/bottle.py
@@ -3455,7 +3455,7 @@
         server_cls = self.options.get('server_class', WSGIServer)
 
         if ':' in self.host:  # Fix wsgiref for IPv6 addresses.
-            if getattr(server_cls, 'address_family') == socket.AF_INET:
+            if server_cls.address_family == socket.AF_INET:
 
                 class server_cls(server_cls):
                     address_family = socket.AF_INET6

```

## Verification

No tests or sandboxed execution were run in this build, so no change or finding is verified.

## Known limitations

- Findings are automated tool output. They have not been manually confirmed and may include false positives.
- Static analysis does not find every vulnerability, and an empty result does not prove the code is safe.
- Only Python source is analysed in this build.
- Severity levels are normalised by RepoGuardian and are not equivalent across tools; see each finding's severity basis.
- Patch proposals have not been executed or tested. 'Approved' means a person accepted the diff, not that the change is verified.
- AI explanations are model output. They may be wrong and have not been verified.

## Recommendations

_Generic, rule-based guidance; not AI-generated._

- Review the 4 high-severity finding(s) before anything else.
- Re-scan after making changes to confirm findings are resolved.
