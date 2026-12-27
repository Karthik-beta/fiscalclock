# fiscalclock in an Excel custom function (trial)

A trial of 0.7: does the WebAssembly module run inside an Excel custom function? **Not yet answered: nobody has run it in Excel.** CI runs the function in Node with Microsoft's [Office-Addin-Mock](https://www.npmjs.com/package/office-addin-mock).

The add-in has one function, over the published [`fiscalclock`](https://www.npmjs.com/package/fiscalclock) npm package:

```text
=FISCAL.LABEL(date, level, definition)
```

- `date` is a date cell or `YYYY-MM-DD` text. A value with a time is refused (`TIMESTAMP_REJECTED`), and so is the 29 February 1900 that Excel's 1900 date system counts. The 1904 date system is detected.
- `level` is `year`, `quarter`, `period` or `week`.
- `definition` is your calendar definition as JSON text, usually a cell. The add-in has no calendars of its own.

The label uses the definition's default naming scheme. It needs a [shared runtime](https://learn.microsoft.com/en-us/office/dev/add-ins/testing/runtimes#shared-runtime), which is a browser runtime on Windows, Mac and the web. There is no build step: the page loads the package's browser entry point through an import map.

## Manual test

About 10 minutes, with Node.js and Excel on the web (a Microsoft account). Run the commands in `integrations/excel/`.

1. `npm ci --ignore-scripts`, then `npx office-addin-dev-certs install`. The second command adds a development certificate authority to your computer's trusted roots; `npx office-addin-dev-certs uninstall` removes it. Expected: both finish without an error.
2. `npm start`, and open `https://localhost:3000/index.html` in the browser. Expected: one line about fiscalclock, with no certificate warning.
3. In a blank workbook in Excel on the web, select **Home** > **Add-ins** > **More Settings** > **Upload My Add-in**, and upload `manifest.xml`. Expected: no error. If the browser asks to let the page reach devices on your local network, that is the add-in on `localhost`.
4. Paste a definition as one line into `A1`, for example the output of `node -e "console.log(JSON.stringify(require('../../docs/examples/retail-4-5-4.json')))"`. Enter `=FISCAL.LABEL(DATE(2024,2,4),"week",$A$1)`. Expected: `FY2024 W01`. **This answers the trial's question.**
5. Enter `=FISCAL.LABEL("2024-02-03","quarter",$A$1)`. Expected: `FY2023 Q4`.
6. Enter `=FISCAL.LABEL(DATE(2024,2,4)+0.5,"week",$A$1)`. Expected: `#VALUE!`, and the error card says `TIMESTAMP_REJECTED`.
7. Enter `=FISCAL.LABEL(60,"week",$A$1)`. Expected: `#VALUE!`.
8. Optional, with desktop Excel: save a blank workbook with **File** > **Options** > **Advanced** > **Use 1904 date system** ticked to OneDrive, open it on the web and repeat step 4. Expected: `FY2024 W01` again.
9. Optional, desktop Excel on Windows: `npx --yes office-addin-debugging start manifest.xml desktop`, repeat step 4, then `npx --yes office-addin-debugging stop manifest.xml`.

The trial passes if step 4 gives the expected label. Note the Excel version, and copy the first error message if a step fails.
