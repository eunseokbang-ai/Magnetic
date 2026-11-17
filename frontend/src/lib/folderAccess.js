// A folder the user picked that the page can read and, on request, write
// one file back into - "청양 베이스 자료 이용"'s "CSV로 파일 저장" puts the
// joined record beside the daily files it was made from.
//
// This is the File System Access API (Chrome and Edge). A plain
// <input webkitdirectory> hands over the files but not the folder, so
// nothing can be written back; where the API is missing, or the browser
// will not open the folder with it (it refuses a few system folders, the
// Downloads folder itself among them), the caller falls back to the input
// and to an ordinary browser download.

export function canPickFolderHandle() {
  return typeof window !== "undefined" && typeof window.showDirectoryPicker === "function";
}

// The files under a folder handle whose names pass `wanted`, subfolders
// included down to `maxDepth` (the folder input is recursive too). Only
// matching files are opened - a download folder can hold thousands.
export async function filesOfFolder(dirHandle, wanted, maxDepth = 3) {
  const files = [];
  let nIgnored = 0;
  const walk = async (dir, depth) => {
    for await (const entry of dir.values()) {
      if (entry.kind === "file") {
        if (wanted(entry.name)) files.push(await entry.getFile());
        else nIgnored += 1;
      } else if (entry.kind === "directory" && depth < maxDepth) {
        await walk(entry, depth + 1);
      }
    }
  };
  await walk(dirHandle, 0);
  return { files, nIgnored };
}

// Write `blob` as `name` in the folder. Resolves to
//   "written"  - done
//   "denied"   - the user did not allow the page to write there
//   "exists"   - a file of that name is there and `overwrite` was not set
export async function writeFileInFolder(dirHandle, name, blob, { overwrite = false } = {}) {
  if (dirHandle.requestPermission) {
    const permission = await dirHandle.requestPermission({ mode: "readwrite" });
    if (permission !== "granted") return "denied";
  }
  if (!overwrite) {
    try {
      await dirHandle.getFileHandle(name);
      return "exists";
    } catch (e) {
      if (e?.name !== "NotFoundError") throw e;
    }
  }
  const fileHandle = await dirHandle.getFileHandle(name, { create: true });
  const writable = await fileHandle.createWritable();
  try {
    await writable.write(blob);
  } finally {
    await writable.close();
  }
  return "written";
}
