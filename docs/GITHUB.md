# Repository handoff — actual group owner pending
No remote repository has been created for these new studies. The user is not a member of this group.

The actual group owner should create one public course repository, then run these commands from this study folder, substituting the real URL:

```powershell
git init -b main
git add .
git commit -m "Add case study application and verification"
git remote add origin https://github.com/ACTUAL-OWNER/ACTUAL-REPOSITORY.git
git push -u origin main
git switch -c feature/member-reviewed-change
```

Each real member must understand the code, make genuine assigned changes, commit with their own identity, open pull requests and have another member review them. Do not manufacture earlier commits, dates, reviews or contributions. Add repository URL and real contributor roles to README only after they exist. Keep .env, data/, .venv/ and node_modules/ out of Git. Confirm git status before publishing. Deployment is deferred to the group.
