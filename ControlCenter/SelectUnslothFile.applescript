
on run argv
    try
        set initialFolder to POSIX file (item 1 of argv) as alias
        set selectedFile to choose file with prompt "Select the Unsloth SQLite database" default location initialFolder
        return POSIX path of selectedFile
    on error number -128
        return ""
    end try
end run
