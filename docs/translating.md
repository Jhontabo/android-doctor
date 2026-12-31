# Adding or improving a language

[Español](es/traducir.md)

Android Doctor comes in English and Spanish. Any other language is welcome, and you do not need to know how to program: **each language is a single file.**

## Add a language

1. Fork the repository.
2. Copy `src/android_doctor/locales/es.json` with your [language code](https://en.wikipedia.org/wiki/List_of_ISO_639_language_codes) as its name, for example `pt.json` or `fr.json`.
3. Fill in `_language`: the name of the language in that language, and its decimal sign.
4. Translate the text on the **right** of each line. Leave the English on the left as it is.

   ```json
   {
     "_language": { "name": "Português", "decimal": "," },
     "Cancel": "Cancelar",
     "Storage {percent}% full": "Armazenamento {percent}% cheio"
   }
   ```

5. Open a pull request.

That is all. The language appears in the window menu and in `--lang` without touching the code.

To translate the [website](https://jhontabo.github.io/android-doctor/) too, copy `site/texts/en.json` in the same way.

## Rules

- **Keep the parts in braces**, such as `{percent}`. You can move them within the sentence.
- **You can leave texts out.** They are shown in English until someone translates them.
- **Use plain words.** Many users are not technical.
- **Do not soften warnings**, such as "This can't be undone."
- Command names such as `android-doctor undo` stay in English. The Spanish ones are aliases.
- `DELETE` and `yes` are words the user types. Choose something easy to type.

## Try it

```sh
pip install -e ".[dev]"
pytest tests/test_i18n.py
android-doctor --lang pt window
```

The tests also run on your pull request. They check that the file is valid, that the parts in braces match, and that no old texts are left.

## When you change the code

Write new texts in English inside `t("...")` and add the Spanish version to `es.json`. The tests fail if Spanish is missing. Other languages can be completed later.
