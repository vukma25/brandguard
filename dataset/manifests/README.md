# BrandGuard evaluation manifests

Place dataset manifests in this directory. Supported formats are YAML and JSON.

Example YAML entry:

```yaml
items:
  - origin_domain: example.com
    domain: exarnple.com
    label: suspicious
    risk_score: 0.72
  - origin_domain: example.com
    domain: login.example.com
    label: benign
    risk_score: 0.12
```

Labels are `benign` or `suspicious`. Relative HTML and screenshot paths are resolved
from the manifest directory.
