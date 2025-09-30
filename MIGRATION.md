# Migration Guide

This guide helps you migrate from the previous version of IMT Chat Bot Pro to the new version with comprehensive security and code quality improvements.

## Overview

The new version introduces:
- Enhanced security features
- Better error handling
- Database connection pooling
- Modular code structure
- Configuration validation
- Rate limiting

## Breaking Changes

### 1. Configuration Changes

**Old**: Configuration directly in `app.py`
**New**: Centralized `Config` class in `config.py`

**Action Required**:
- Create `.env` file from `.env.example`
- Move all environment variables to `.env`
- Ensure `SECRET_KEY` is at least 32 characters

### 2. Debug Mode

**Old**: `debug=True` hardcoded in `app.run()`
**New**: Controlled by `FLASK_DEBUG` environment variable

**Action Required**:
- Add `FLASK_DEBUG=False` to `.env` for production
- Set `FLASK_DEBUG=True` only for development

### 3. Admin Authorization

**Old**: Manual `if current_user.email != ADMIN_EMAIL` checks
**New**: `@admin_required` decorator

**Impact**: Admin-only endpoints now return consistent 403 errors

### 4. Error Responses

**Old**: Inconsistent error response formats
**New**: Standardized error responses with proper HTTP status codes

**Example**:
```json
{
  "error": "Error message"
}
```

### 5. File Upload Validation

**Old**: Basic file extension checks
**New**: Comprehensive validation with size limits and secure filename handling

**Impact**: Some previously allowed files may now be rejected

## Migration Steps

### Step 1: Backup Current System

```bash
# Backup database
mysqldump -u username -p imt_chatbot_db > backup_$(date +%Y%m%d).sql

# Backup files
cp -r backend backend_backup_$(date +%Y%m%d)
```

### Step 2: Update Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### Step 3: Configure Environment

```bash
# Copy example environment file
cp .env.example .env

# Edit with your configuration
nano .env  # or your preferred editor
```

Required variables:
```env
SECRET_KEY=your-32-character-minimum-secret-key
FLASK_DEBUG=False
DB_USER=your_db_user
DB_PASSWORD=your_db_password
DB_HOST=localhost
DB_NAME=imt_chatbot_db
ADMIN_EMAIL=admin@yourdomain.com
OPENAI_API_KEY=your_openai_api_key
```

### Step 4: Update Database Schema

The new version adds indexes and improves relationships. Run:

```python
from app import app, db
with app.app_context():
    # This will add new indexes and update relationships
    db.create_all()
```

### Step 5: Test Configuration

```bash
python3 -c "from config import Config; errors = Config.validate(); print('OK' if not errors else errors)"
```

### Step 6: Test Application

Start the application in development mode first:

```bash
FLASK_DEBUG=True python3 app.py
```

Test critical functionality:
- [ ] User login
- [ ] User signup
- [ ] Chat functionality
- [ ] File upload
- [ ] Admin document upload
- [ ] Profile picture upload

### Step 7: Deploy to Production

1. Stop the current application
2. Deploy new code
3. Restart with production settings:

```bash
FLASK_DEBUG=False python3 app.py
# Or with Gunicorn:
gunicorn -w 4 -b 0.0.0.0:5001 app:app
```

## Configuration Comparison

### Old Configuration

```python
# In app.py
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
app.config['SQLALCHEMY_DATABASE_URI'] = f'mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
```

### New Configuration

```python
# In config.py
class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', '')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 10,
        'pool_recycle': 3600,
        'pool_pre_ping': True,
        'max_overflow': 20
    }
    # ... more settings
```

## New Features Available

### 1. Rate Limiting

Protect your API from abuse:

```python
@rate_limit(max_requests=30, window_seconds=60)
def my_endpoint():
    pass
```

### 2. Input Validation

Validate user inputs:

```python
from security import SecurityValidator

is_valid = SecurityValidator.validate_email(email)
is_valid, error = SecurityValidator.validate_password(password)
```

### 3. Error Handling

Use custom exceptions:

```python
from exceptions import ValidationError, AuthenticationError

if not user:
    raise AuthenticationError("Invalid credentials")
```

### 4. Admin Protection

Use the decorator:

```python
@admin_required
def admin_endpoint():
    pass
```

### 5. File Validation

Validate file uploads:

```python
from security import FileValidator

is_valid, error = FileValidator.validate_upload(
    file, allowed_extensions, max_size
)
```

## Database Changes

### New Indexes

The following indexes are added for better performance:

- `user.email` (unique index)
- `user.phone_number` (unique index)
- `chat_history.user_id`
- `chat_history.conversation_id`
- `chat_history.timestamp`
- `admin_document.category`

### New Relationships

- `User.chat_history` relationship with cascade delete
- `AdminDocument.faqs` relationship with cascade delete

### Foreign Key Constraints

- `chat_history.user_id` → `user.id` (ON DELETE CASCADE)
- `faq.document_id` → `admin_document.id` (ON DELETE CASCADE)

## Performance Improvements

1. **Connection Pooling**: Reuses database connections
2. **Pre-ping**: Validates connections before use
3. **Indexes**: Faster queries on common lookups
4. **Text Chunking**: Optimized with overlap for better search

## Security Enhancements

1. **Password Validation**: Enforces strong passwords
2. **File Size Limits**: Prevents abuse
3. **Rate Limiting**: Protects against brute force
4. **Session Security**: HttpOnly, Secure, SameSite cookies
5. **Input Sanitization**: Prevents injection attacks
6. **Secure File Handling**: Prevents path traversal

## Rollback Plan

If issues occur, you can rollback:

```bash
# Stop the new application
# Restore the backup
rm -rf backend
mv backend_backup_YYYYMMDD backend

# Restore database if needed
mysql -u username -p imt_chatbot_db < backup_YYYYMMDD.sql

# Start old application
cd backend
python3 app.py
```

## Common Migration Issues

### Issue 1: Configuration Validation Fails

**Error**: "Configuration Error: SECRET_KEY is required"

**Solution**: Ensure `.env` file exists and contains all required variables

### Issue 2: Import Errors

**Error**: "ModuleNotFoundError: No module named 'config'"

**Solution**: Install dependencies: `pip install -r requirements.txt`

### Issue 3: Database Connection Pool Errors

**Error**: "QueuePool limit exceeded"

**Solution**: Adjust pool settings in `config.py`:
```python
SQLALCHEMY_ENGINE_OPTIONS = {
    'pool_size': 20,  # Increase if needed
    'max_overflow': 40
}
```

### Issue 4: Rate Limit Errors

**Error**: "429 Too Many Requests"

**Solution**: This is expected behavior. Adjust rate limits in endpoint decorators if needed.

### Issue 5: File Upload Rejections

**Error**: "File size exceeds maximum allowed size"

**Solution**: Adjust `MAX_CONTENT_LENGTH` in `config.py` if larger files are needed

## Testing After Migration

### Functional Testing

Test all critical paths:

1. User Registration
2. User Login
3. Password Change
4. Chat Functionality
5. File Upload (user documents)
6. Admin Login
7. Admin Document Upload
8. Document Deletion
9. FAQ Generation

### Security Testing

Verify security features work:

1. Try weak passwords (should be rejected)
2. Try invalid file types (should be rejected)
3. Try files over size limit (should be rejected)
4. Try rapid requests (should be rate limited)
5. Try accessing admin endpoints as regular user (should be denied)

### Performance Testing

Monitor performance:

1. Check database connection pool usage
2. Monitor response times
3. Check memory usage
4. Review logs for errors

## Support

If you encounter issues during migration:

1. Check application logs in `backend/app.log`
2. Review this migration guide
3. Check SECURITY.md and SETUP.md
4. Create an issue on GitHub with:
   - Error messages
   - Steps to reproduce
   - Your configuration (without sensitive data)

## Post-Migration Tasks

After successful migration:

- [ ] Monitor logs for 24 hours
- [ ] Test all functionality
- [ ] Update documentation
- [ ] Train users on any interface changes
- [ ] Set up log rotation
- [ ] Configure monitoring/alerting
- [ ] Schedule regular backups
