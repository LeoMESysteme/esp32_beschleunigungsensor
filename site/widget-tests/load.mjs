// For the tests of the interactive figures: the model of a widget without a page, and the text of a file of the repository.
import { readFileSync } from "node:fs";
import { createContext, runInContext } from "node:vm";

export const source = (path) => readFileSync(new URL(`../../${path}`, import.meta.url), "utf8").replaceAll("\r\n", "\n");
export function model(name) {
    const context = createContext({ console });
    context.globalThis = context.window = context;
    runInContext(source(`site/theme/widgets/${name}.js`), context);
    return context.WidgetModel;
}
