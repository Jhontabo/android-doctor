# Añadir o mejorar un idioma

[English](../translating.md)

Android Doctor viene en inglés y español. Cualquier otro idioma es bienvenido, y no hace falta saber programar: **cada idioma es un solo archivo.**

## Añadir un idioma

1. Haz un fork del repositorio.
2. Copia `src/android_doctor/locales/es.json` con el [código de tu idioma](https://es.wikipedia.org/wiki/ISO_639-1) como nombre, por ejemplo `pt.json` o `fr.json`.
3. Completa `_language`: el nombre del idioma en ese idioma y su signo decimal.
4. Traduce el texto de la **derecha** de cada línea. Deja igual el inglés de la izquierda.

   ```json
   {
     "_language": { "name": "Português", "decimal": "," },
     "Cancel": "Cancelar",
     "Storage {percent}% full": "Armazenamento {percent}% cheio"
   }
   ```

5. Abre un pull request.

Eso es todo. El idioma aparece en el menú de la ventana y en `--lang` sin tocar el código.

Para traducir también la [página web](https://jhontabo.github.io/android-doctor/es/), copia `site/texts/en.json` de la misma forma.

## Reglas

- **Conserva las partes entre llaves**, como `{percent}`. Puedes moverlas dentro de la frase.
- **Puedes dejar textos sin traducir.** Se muestran en inglés hasta que alguien los complete.
- **Usa palabras sencillas.** Muchos usuarios no son técnicos.
- **No suavices los avisos**, como "No se puede deshacer".
- Los comandos como `android-doctor undo` se quedan en inglés. Los que hay en español son alias.
- `DELETE` y `yes` son palabras que la persona escribe. Elige algo fácil de teclear.

## Probarlo

```sh
pip install -e ".[dev]"
pytest tests/test_i18n.py
android-doctor --lang pt window
```

Las pruebas también se ejecutan en tu pull request. Comprueban que el archivo sea válido, que coincidan las llaves y que no queden textos antiguos.

## Si cambias el código

Escribe los textos nuevos en inglés dentro de `t("...")` y añade el español a `es.json`. Las pruebas fallan si falta el español. Los demás idiomas se pueden completar después.
