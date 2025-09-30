# Setup Guide - IMT Chat Bot Pro

This guide provides step-by-step instructions for setting up the IMT Chat Bot Pro application with all security features enabled.

## Prerequisites

- Python 3.8 or higher
- MySQL database server
- OpenAI API key (for AI functionality)

## Installation Steps

### 1. Clone the Repository

```bash
git clone https://github.com/shreenamtiwari/IMT-Chat-Bot-Pro.git
cd IMT-Chat-Bot-Pro/backend
```

### 2. Create Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy the example environment file and configure it:

```bash
cp .env.example .env
```

Edit `.env` with your configuration:

```env
# Flask Configuration
SECRET_KEY=your-very-long-secret-key-at-least-32-characters-long
FLASK_DEBUG=False  # Set to True only for development

# Database Configuration
DB_USER=your_database_user
DB_PASSWORD=your_strong_database_password
DB_HOST=localhost
DB_NAME=imt_chatbot_db

# Admin Configuration
ADMIN_EMAIL=admin@yourdomain.com

# OpenAI Configuration
OPENAI_API_KEY=sk-your-openai-api-key-here

# Optional: Logging Configuration
LOG_LEVEL=INFO
```

### 5. Generate a Secure Secret Key

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Use the output as your `SECRET_KEY` in `.env`.

### 6. Set Up Database

Create the MySQL database:

```sql
CREATE DATABASE imt_chatbot_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'your_database_user'@'localhost' IDENTIFIED BY 'your_strong_database_password';
GRANT ALL PRIVILEGES ON imt_chatbot_db.* TO 'your_database_user'@'localhost';
FLUSH PRIVILEGES;
```

### 7. Initialize Database Tables

The application will automatically create tables on first run:

```bash
python3 app.py
```

Or create them manually in Python:

```python
from app import app, db
with app.app_context():
    db.create_all()
```

### 8. Create Required Directories

The application creates these automatically, but you can create them manually if needed:

```bash
mkdir -p static/uploads/profiles
mkdir -p admin_documents
mkdir -p chroma_db
```

## Configuration Details

### Security Settings

The application includes several security configurations that are automatically set based on the `FLASK_DEBUG` setting:

- **Production Mode** (`FLASK_DEBUG=False`):
  - Secure cookies enabled
  - Session cookie secure flag set
  - Debug mode disabled
  
- **Development Mode** (`FLASK_DEBUG=True`):
  - Secure cookies disabled (works without HTTPS)
  - Debug mode enabled

### Database Connection Pooling

The application uses connection pooling for better performance:

- **Pool Size**: 10 connections
- **Max Overflow**: 20 additional connections
- **Pool Recycle**: 3600 seconds (1 hour)
- **Pre-ping**: Enabled (health check before use)

### File Upload Limits

- **Maximum File Size**: 16MB for documents
- **Profile Picture Size**: 5MB maximum
- **Allowed Document Types**: pdf, docx, doc, txt, csv, xlsx, xls, json
- **Allowed Image Types**: png, jpg, jpeg, gif

### Rate Limiting

Default rate limits per IP address:

- Signup: 5 attempts per 5 minutes
- Login: 10 attempts per 5 minutes
- Chat: 30 requests per minute
- File Upload: 10 uploads per minute
- Admin Document Upload: 20 uploads per 5 minutes

## Running the Application

### Development Mode

```bash
python3 app.py
```

The application will be available at `http://localhost:5001`.

### Production Mode

For production, use a WSGI server like Gunicorn:

```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5001 app:app
```

With Nginx as reverse proxy (recommended):

```nginx
server {
    listen 80;
    server_name yourdomain.com;
    
    location / {
        proxy_pass http://127.0.0.1:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /static {
        alias /path/to/IMT-Chat-Bot-Pro/backend/static;
    }
}
```

## Verification

### Test Configuration

Check if configuration is valid:

```bash
python3 -c "from config import Config; errors = Config.validate(); print('Configuration OK' if not errors else f'Errors: {errors}')"
```

### Test Database Connection

```bash
python3 -c "from app import app, db; app.app_context().push(); db.create_all(); print('Database connection OK')"
```

### Test Module Imports

```bash
python3 -c "from app import app; print('Application initialized successfully')"
```

## Troubleshooting

### Common Issues

1. **Import Error: No module named 'dotenv'**
   - Solution: Install dependencies: `pip install -r requirements.txt`

2. **Database Connection Error**
   - Verify MySQL is running
   - Check database credentials in `.env`
   - Ensure database exists and user has permissions

3. **SECRET_KEY is required**
   - Generate a secure key and add it to `.env`

4. **OpenAI API Error**
   - Verify API key is correct in `.env`
   - Check API key has sufficient credits

5. **File Upload Fails**
   - Check directory permissions for `admin_documents` and `static/uploads`
   - Verify file size is within limits

### Debug Mode

To enable detailed error messages during development:

```env
FLASK_DEBUG=True
LOG_LEVEL=DEBUG
```

**Warning**: Never use debug mode in production!

## Security Best Practices

1. **Never commit `.env` file** - It's already in `.gitignore`
2. **Use strong passwords** - Minimum 8 characters with mixed case and numbers
3. **Rotate secrets regularly** - Change SECRET_KEY and API keys periodically
4. **Keep dependencies updated** - Run `pip list --outdated` regularly
5. **Monitor logs** - Check `app.log` for suspicious activity
6. **Use HTTPS in production** - Set `SESSION_COOKIE_SECURE=True`
7. **Set up backups** - Regular database and file backups
8. **Limit admin access** - Only use admin accounts when necessary

## Monitoring

### Log Files

- **Location**: `backend/app.log`
- **Format**: `%(asctime)s %(levelname)s [%(name)s] %(message)s`
- **Rotation**: Set up logrotate for production

### Health Checks

The application logs important events:

- User signups and logins
- Failed authentication attempts
- File uploads and processing
- Admin operations
- API errors

## Maintenance

### Regular Tasks

1. **Weekly**:
   - Review logs for errors or suspicious activity
   - Check disk space usage

2. **Monthly**:
   - Update dependencies: `pip install --upgrade -r requirements.txt`
   - Review and rotate API keys if needed
   - Clean up old temporary files

3. **Quarterly**:
   - Security audit
   - Performance testing
   - Database optimization

## Support

For issues or questions:

1. Check this documentation
2. Review SECURITY.md for security-related questions
3. Check application logs for error details
4. Create an issue on GitHub

## Additional Resources

- [Flask Documentation](https://flask.palletsprojects.com/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- [OpenAI API Documentation](https://platform.openai.com/docs)
- [Security Best Practices](./SECURITY.md)
