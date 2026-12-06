# Disk Space Finder

Find the 20 largest files in any folder, including its subfolders. The scan runs in the background and shows the total size of readable files. Select a result to copy its full path or open its containing folder.

## Run on Windows

1. Install [Python 3](https://www.python.org/downloads/) with Tcl/Tk support.
2. Open a terminal in this project folder and run `py app.py`.
3. Choose a folder and click **Scan folder**.

On macOS or Linux, run `python3 app.py` with Tkinter installed. Linux may require the distribution's Tkinter package, such as `python3-tk` on Ubuntu.

Scans run locally and only read file metadata. The sizes shown are logical file sizes. The scan skips symbolic links and reports read errors alongside the results.

## Optimize tab

View free and used space for the drive containing the folder selected in **File scanner**. Use the shortcuts to scan Downloads or the system temporary folder. On Windows, open **Storage settings** to review built-in cleanup options. The app only reads disk usage and file metadata.
