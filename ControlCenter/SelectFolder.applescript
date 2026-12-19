
on run argv
    try
        set initialFolder to POSIX file (item 1 of argv) as alias
        set selectedFolder to choose folder with prompt "Select the root folder" default location initialFolder
        return POSIX path of selectedFolder
    on error number -128
        return ""
    end try
end run
