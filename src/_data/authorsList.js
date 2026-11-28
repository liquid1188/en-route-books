// People who get a profile page: anyone credited as an author, editor, translator, illustrator, or compiler.
// Writers of a foreword or preface alone are credited on the book page without a profile.
import fs from "fs";
import path from "path";
const dir = path.dirname(new URL(import.meta.url).pathname);
export default function () {
  return JSON.parse(fs.readFileSync(path.join(dir, "people.json"), "utf8")).filter((p) => p.listed);
}
