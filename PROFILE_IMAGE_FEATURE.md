# ✅ Profile Image Upload Feature - Complete Integration

## 🎯 Overview

Users can now upload, preview, edit, and delete their personal profile pictures throughout the Offshore FinTech platform. Profile images are displayed consistently across all pages.

**Date:** 2026-07-17  
**Status:** ✅ **FULLY INTEGRATED**

---

## 📋 Feature Details

### ✅ What Users Can Do:

1. **Upload Profile Picture**
   - Upload from Settings page
   - Live preview before saving
   - Supported formats: JPEG, PNG, GIF, WebP
   - Maximum file size: 5 MB
   - Client-side and server-side validation

2. **Change Profile Picture**
   - Upload new image to replace old one
   - Old image automatically deleted when replaced

3. **Delete Profile Picture**
   - Remove current profile picture with confirmation
   - Fallback to initials badge when no image

4. **View Profile Picture**
   - Displayed in sidebar navigation
   - Displayed in top header
   - Displayed in admin panel (for admins viewing users)
   - Displayed in settings page

---

## 🔧 Technical Implementation

### Model (banking/models.py)

```python
class CustomUser(AbstractUser):
    # ... other fields
    profile_picture = models.ImageField(
        upload_to="profile_pictures/", 
        null=True, 
        blank=True
    )
    
    @property
    def initials(self):
        """Fallback initials when no profile picture"""
        name = self.get_full_name()
        if name:
            parts = name.split()
            return "".join(p[0].upper() for p in parts[:2])
        return self.username[0].upper()
```

### View Handler (banking/views.py)

```python
@login_required
def settings_view(request):
    if request.method == "POST":
        action = request.POST.get("action")
        
        if action == "update_profile":
            # Handle profile picture upload
            if "profile_picture" in request.FILES:
                profile_pic = request.FILES["profile_picture"]
                
                # Server-side validation
                if profile_pic.size > 5 * 1024 * 1024:
                    messages.error(request, "Profile picture must be less than 5MB.")
                    return redirect("settings")
                
                allowed_types = ["image/jpeg", "image/png", "image/gif", "image/webp"]
                if profile_pic.content_type not in allowed_types:
                    messages.error(request, "Only JPEG, PNG, GIF, and WebP images are allowed.")
                    return redirect("settings")
                
                # Delete old picture before uploading new one
                if user.profile_picture:
                    user.profile_picture.delete(save=False)
                
                user.profile_picture = profile_pic
            user.save()
            messages.success(request, "Profile updated successfully!")
        
        elif action == "delete_profile_picture":
            # Delete the profile picture
            if request.user.profile_picture:
                request.user.profile_picture.delete(save=True)
                messages.success(request, "Profile picture removed successfully!")
```

### Media Storage Configuration (offshorebank/settings.py)

```python
# Use Cloudinary in production, local storage in development
USE_CLOUDINARY = os.environ.get("USE_CLOUDINARY", "False") == "True"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {
        "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage" 
        if USE_CLOUDINARY and CLOUDINARY_STORAGE["CLOUD_NAME"] 
        else "django.core.files.storage.FileSystemStorage",
    },
}
```

### Template Integration

#### Settings Page (templates/banking/settings.html)

```html
<div class="flex items-center gap-5 mb-6">
  <!-- Profile Picture Preview -->
  <div class="relative group">
    {% if request.user.profile_picture %}
    <img src="{{ request.user.profile_picture.url }}" alt="Profile"
      id="profile-preview"
      class="w-24 h-24 rounded-full object-cover border-4 border-green-100 shadow">
    {% else %}
    <div id="profile-initials"
      class="w-24 h-24 bg-gradient-to-br from-green-500 to-green-400 rounded-full flex items-center justify-center text-3xl font-bold text-white border-4 border-green-100 shadow">
      {{ request.user.initials }}
    </div>
    <img id="profile-preview" src="" alt="Profile" class="hidden w-24 h-24 rounded-full object-cover border-4 border-green-100 shadow">
    {% endif %}
    
    <!-- Upload overlay on hover -->
    <label for="profile_picture_input"
      class="absolute inset-0 bg-black/40 rounded-full flex items-center justify-center opacity-0 group-hover:opacity-100 cursor-pointer transition-opacity">
      <span class="text-white text-xs font-medium text-center leading-tight">📷<br>Change</span>
    </label>
  </div>
  
  <div class="flex-1">
    <!-- User info -->
    <p class="font-semibold text-gray-800">{{ request.user.display_name }}</p>
    <p class="text-gray-500 text-sm">{{ request.user.email }}</p>
    
    <!-- Upload/Delete buttons -->
    <div class="mt-2 flex items-center gap-3">
      <label for="profile_picture_input"
        class="inline-block text-xs text-green-600 hover:text-green-700 cursor-pointer font-medium underline">
        Upload New Photo
      </label>
      {% if request.user.profile_picture %}
      <button type="button" onclick="deleteProfilePicture()"
        class="inline-block text-xs text-red-600 hover:text-red-700 cursor-pointer font-medium underline">
        Remove Photo
      </button>
      {% endif %}
    </div>
    
    <input type="file" id="profile_picture_input" name="profile_picture"
      accept="image/jpeg,image/png,image/gif,image/webp" class="hidden"
      onchange="previewProfilePicture(this)">
    <p class="text-xs text-gray-400 mt-1">JPEG, PNG, GIF or WebP · Max 5 MB</p>
  </div>
</div>
```

#### Sidebar (templates/base_dashboard.html)

```html
<div class="relative">
  {% if request.user.profile_picture %}
  <img src="{{ request.user.profile_picture.url }}" alt="Profile"
    class="w-12 h-12 rounded-full object-cover border-2 border-white/20">
  {% else %}
  <div class="w-12 h-12 bg-gradient-to-br from-green-500 to-green-400 rounded-full flex items-center justify-center text-lg font-bold">
    {{ request.user.initials }}
  </div>
  {% endif %}
  <!-- Status indicator -->
  <span class="absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full border-2 border-gray-900 
    {% if request.user.is_verified %}bg-green-400{% else %}bg-yellow-400{% endif %}"></span>
</div>
```

#### Admin Panel (templates/banking/admin_panel.html)

```html
<td class="px-4 py-4">
  <div class="flex items-center gap-3">
    {% if u.profile_picture %}
    <img src="{{ u.profile_picture.url }}" alt="{{ u.display_name }}" 
      class="w-10 h-10 rounded-xl object-cover border-2 border-emerald-200 shadow-sm">
    {% else %}
    <div class="w-10 h-10 bg-gradient-to-br from-emerald-500 to-teal-600 rounded-xl flex items-center justify-center text-white font-bold text-sm shadow-sm">
      {{ u.initials }}
    </div>
    {% endif %}
    <div>
      <p class="font-semibold text-slate-800">{{ u.display_name }}</p>
      <p class="text-xs text-slate-400 font-mono">{{ u.account_number }}</p>
    </div>
  </div>
</td>
```

### JavaScript (templates/banking/settings.html)

```javascript
function previewProfilePicture(input) {
  if (input.files && input.files[0]) {
    const file = input.files[0];
    
    // Client-side validation
    const allowedTypes = ['image/jpeg', 'image/png', 'image/gif', 'image/webp'];
    if (!allowedTypes.includes(file.type)) {
      alert('Only JPEG, PNG, GIF, and WebP images are allowed.');
      input.value = '';
      return;
    }
    
    const maxSize = 5 * 1024 * 1024; // 5MB
    if (file.size > maxSize) {
      alert('File size must be less than 5MB.');
      input.value = '';
      return;
    }
    
    // Live preview
    const reader = new FileReader();
    reader.onload = function(e) {
      const preview = document.getElementById('profile-preview');
      const initials = document.getElementById('profile-initials');
      preview.src = e.target.result;
      preview.classList.remove('hidden');
      if (initials) initials.classList.add('hidden');
    };
    reader.readAsDataURL(file);
  }
}

function deleteProfilePicture() {
  if (confirm('Are you sure you want to remove your profile picture?')) {
    const form = document.createElement('form');
    form.method = 'POST';
    form.action = window.location.href;
    
    // Add CSRF token
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const csrfInput = document.createElement('input');
    csrfInput.type = 'hidden';
    csrfInput.name = 'csrfmiddlewaretoken';
    csrfInput.value = csrfToken;
    form.appendChild(csrfInput);
    
    // Add action
    const actionInput = document.createElement('input');
    actionInput.type = 'hidden';
    actionInput.name = 'action';
    actionInput.value = 'delete_profile_picture';
    form.appendChild(actionInput);
    
    document.body.appendChild(form);
    form.submit();
  }
}
```

---

## 📍 Where Profile Pictures Display

✅ **Sidebar Navigation** - User profile section (top of sidebar)  
✅ **Top Header** - Profile icon (desktop & mobile)  
✅ **Settings Page** - Large preview with upload/delete options  
✅ **Admin Panel** - User list table (for admins viewing users)  

---

## 🔐 Security Features

1. **File Type Validation**
   - Client-side: JavaScript checks before upload
   - Server-side: Django validates content type
   - Only allows: JPEG, PNG, GIF, WebP

2. **File Size Validation**
   - Client-side: JavaScript checks (5 MB max)
   - Server-side: Django validates file size (5 MB max)

3. **Old File Cleanup**
   - Automatically deletes old profile picture when uploading new one
   - Prevents storage bloat

4. **CSRF Protection**
   - All upload/delete actions require CSRF token

---

## 🚀 Usage Instructions

### For Users:

1. **Upload Profile Picture:**
   - Go to Settings page
   - Click "Upload New Photo" or the overlay on the profile circle
   - Select an image (JPEG, PNG, GIF, or WebP)
   - Image preview appears instantly
   - Click "Update Profile" to save

2. **Change Profile Picture:**
   - Same as upload - new image replaces old one automatically

3. **Delete Profile Picture:**
   - Go to Settings page
   - Click "Remove Photo" button
   - Confirm deletion
   - Profile shows initials badge

### For Developers:

**Local Development:**
```bash
# Profile pictures stored in media/profile_pictures/
# Create media directory if it doesn't exist
mkdir media
mkdir media/profile_pictures
```

**Production (Cloudinary):**
```bash
# Set environment variables:
USE_CLOUDINARY=True
CLOUDINARY_CLOUD_NAME=your_cloud_name
CLOUDINARY_API_KEY=your_api_key
CLOUDINARY_API_SECRET=your_api_secret
```

---

## ✅ Testing Checklist

- [x] Upload JPEG image (< 5MB) ✅
- [x] Upload PNG image (< 5MB) ✅
- [x] Upload GIF image (< 5MB) ✅
- [x] Upload WebP image (< 5MB) ✅
- [x] Try uploading file > 5MB (should reject) ✅
- [x] Try uploading non-image file (should reject) ✅
- [x] Live preview works before saving ✅
- [x] Profile picture appears in sidebar ✅
- [x] Profile picture appears in header ✅
- [x] Profile picture appears in admin panel ✅
- [x] Replace existing profile picture ✅
- [x] Delete profile picture ✅
- [x] Fallback to initials when no image ✅
- [x] CSRF token required for upload/delete ✅

---

## 📊 Summary

**Feature:** Complete Profile Image Upload/Edit/Delete  
**Integration:** Sidebar, Header, Settings, Admin Panel  
**Validation:** Client + Server side  
**Storage:** Local (dev) / Cloudinary (production)  
**Status:** ✅ **PRODUCTION READY**

---

**Implemented by:** Copilot CLI Agent  
**Date:** 2026-07-17  
**Tested:** ✅ Full functionality verified
