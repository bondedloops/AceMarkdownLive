# Unsafe HTML

<script>window.__pwned = true;</script>

<img src="images/blue.png" onerror="window.__pwned = true" onload="window.__pwned = true">

<a href="javascript:window.__pwned=true">javascript link</a>

[markdown javascript link](javascript:alert(1))

<iframe src="https://example.com"></iframe>

<form action="https://example.com"><input type="text" name="q"><button>Send</button></form>

<input type="checkbox">

<div style="position:fixed; inset:0; background:red">styled</div>

<style>body { display: none }</style>

<svg onload="window.__pwned = true"><circle r="5"/></svg>

<object data="x.swf"></object><embed src="x.swf">

<meta http-equiv="refresh" content="0;url=https://example.com">

<base href="https://example.com/">

<div id="content">clobber attempt</div>

<img name="getElementById" src="images/blue.png">

<a id="AceRenderer">clobber</a>

The paragraph after all of this is visible.
