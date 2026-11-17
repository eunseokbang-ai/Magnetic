import { describe, expect, it } from "vitest";
import { filesOfFolder, writeFileInFolder } from "./folderAccess";

// Stand-ins for FileSystemDirectoryHandle / FileSystemFileHandle with the
// members the code uses.
function fileHandle(name, store) {
  return {
    kind: "file",
    name,
    getFile: async () => ({ name, opened: true }),
    createWritable: async () => ({
      write: async (blob) => {
        store[name] = blob;
      },
      close: async () => {
        store.closed = (store.closed || 0) + 1;
      },
    }),
  };
}

function folder(entries, { permission = "granted", written = {} } = {}) {
  return {
    kind: "directory",
    written,
    asked: [],
    async *values() {
      for (const e of entries) yield e;
    },
    async requestPermission(opts) {
      this.asked.push(opts.mode);
      return permission;
    },
    async getFileHandle(name, opts = {}) {
      const found = entries.find((e) => e.kind === "file" && e.name === name);
      if (found) return found;
      if (!opts.create) {
        const err = new Error("not found");
        err.name = "NotFoundError";
        throw err;
      }
      const made = fileHandle(name, written);
      entries.push(made);
      return made;
    },
  };
}

const isMin = (name) => /\.min$/i.test(name);

describe("filesOfFolder", () => {
  it("opens only the wanted files, subfolders included", async () => {
    const store = {};
    const dir = folder([
      fileHandle("cyg20261103pmin.min", store),
      fileHandle("invoice.pdf", store),
      folder([fileHandle("cyg20261110pmin.min", store), fileHandle("notes.txt", store)]),
    ]);
    const { files, nIgnored } = await filesOfFolder(dir, isMin);
    expect(files.map((f) => f.name).sort()).toEqual(["cyg20261103pmin.min", "cyg20261110pmin.min"]);
    expect(nIgnored).toBe(2);
  });

  it("stops at the depth limit", async () => {
    const store = {};
    const deep = folder([folder([folder([folder([fileHandle("deep.min", store)])])])]);
    expect((await filesOfFolder(deep, isMin, 2)).files).toEqual([]);
    expect((await filesOfFolder(deep, isMin, 4)).files.map((f) => f.name)).toEqual(["deep.min"]);
  });
});

describe("writeFileInFolder", () => {
  it("asks to write, then writes the file beside the others", async () => {
    const dir = folder([fileHandle("cyg20261103pmin.min", {})]);
    expect(await writeFileInFolder(dir, "cyg_base.csv", "DATA")).toBe("written");
    expect(dir.asked).toEqual(["readwrite"]);
    expect(dir.written["cyg_base.csv"]).toBe("DATA");
    expect(dir.written.closed).toBe(1);
  });

  it("writes nothing when the user does not allow it", async () => {
    const dir = folder([], { permission: "denied" });
    expect(await writeFileInFolder(dir, "cyg_base.csv", "DATA")).toBe("denied");
    expect(dir.written).toEqual({});
  });

  it("does not replace a file that is already there unless told to", async () => {
    const store = {};
    const dir = folder([fileHandle("cyg_base.csv", store)]);
    expect(await writeFileInFolder(dir, "cyg_base.csv", "NEW")).toBe("exists");
    expect(store["cyg_base.csv"]).toBeUndefined();
    expect(await writeFileInFolder(dir, "cyg_base.csv", "NEW", { overwrite: true })).toBe("written");
    expect(store["cyg_base.csv"]).toBe("NEW");
  });
});
