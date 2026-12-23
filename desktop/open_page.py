import subprocess

def open_page(target):
    # Pass the URI directly to Chrome's default profile, not an automation instance.
    try:
        subprocess.run(['/usr/bin/open','-n','-a','Google Chrome','--args',target.as_uri()],
                       check=True,timeout=10)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError('无法启动 Google Chrome，请检查是否已安装。') from exc
    return dict(browser='Chrome')
