import traceback
print('=== bootstrap_test starting ===')
try:
    from app.core.security import hash_password, pwd_context
    from app.config.settings import settings
    pwd = settings.FIRST_ADMIN_PASSWORD if hasattr(settings, 'FIRST_ADMIN_PASSWORD') else 'Admin1234!'
    print('hash test:')
    try:
        print('pwd_context schemes:', pwd_context.schemes())
        print('pwd_context default:', pwd_context.default_scheme())
    except Exception:
        pass
    print('password repr:', repr(pwd))
    try:
        print('password len (chars):', len(pwd))
        print('password len (bytes):', len(pwd.encode()))
    except Exception as _:
        pass
    print('hash result preview:')
    print(hash_password(pwd)[:60])
except Exception as e:
    print('hash error', type(e).__name__, e)
    traceback.print_exc()

try:
    from app.utils.bootstrap import ensure_superadmin
    print('running ensure_superadmin()')
    ensure_superadmin()
    print('ensure_superadmin finished')
except Exception as e:
    print('ensure_superadmin error', type(e).__name__, e)
    traceback.print_exc()

print('=== bootstrap_test finished ===')
