# Compilar o EXE pelo GitHub Actions

O workflow na raiz do repositório, em `.github/workflows/windows.yml`, gera um pacote Windows x64 em um runner `windows-latest`. Ele é acionado manualmente.

## Usar no GitHub

1. Mantenha o projeto em `windows-3.25/` e o workflow em `.github/workflows/windows.yml` na raiz do repositório.
2. Envie os arquivos ao repositório pelo método que preferir. Se já houver um projeto, confira os arquivos antes de enviar.
3. Abra **Actions → Build Larp Trinus Windows → Run workflow** e selecione a branch. Marque a opção OpenVR apenas se quiser a DLL experimental.
4. Ao terminar, abra a execução e baixe **Larp-Trinus-Windows-3.25**, em **Artifacts**. Dentro dele estão o ZIP do aplicativo e o SHA-256.
5. Extraia o ZIP inteiro e abra `Larp-Trinus/Larp-Trinus.exe`. Mantenha `_internal` e `notices` junto do aplicativo.

O artifact fica disponível por até 14 dias, sujeito às políticas do repositório. Em repositórios públicos, considere as condições de redistribuição antes de executar ou compartilhar o pacote.

## O que o workflow faz

- Usa Python 3.12.10 x64 e PyInstaller 6.22.3 em ambiente local.
- Baixa o FFmpeg LGPL de uma release datada do FFmpeg-Builds e verifica SHA-256 fixo. O script falha se o hash mudar.
- Inclui avisos, licença, código-fonte do commit FFmpeg e receitas de compilação com hashes fixos. Registra `-version`, `-buildconf` e `-L` no Windows.
- Executa os testes, incluindo a interface oculta, enumeração de monitores e inicialização de SendInput sem deslocar o cursor. Gera o EXE e, opcionalmente, o driver OpenVR.
- Não cria uma release pública e não altera firewall ou configurações do sistema.

O arquivo `tools/ffmpeg-lock.json` contém as origens e hashes. Para atualizar o FFmpeg, confirme a release e o commit exato, atualize todos os hashes e confira as licenças. As receitas identificam dependências adicionais. A redistribuição pública pode exigir o código-fonte correspondente dessas bibliotecas e outros avisos. Confira a configuração efetiva e as [orientações do FFmpeg](https://ffmpeg.org/legal.html).

## Validação local desta entrega

O download da release e dos arquivos de código-fonte foi conferido por SHA-256. O script PowerShell foi executado em Linux com o cache verificado, incluindo extração e verificação do cabeçalho PE x64. A sintaxe do workflow foi verificada com actionlint. O executável FFmpeg Windows não foi executado nesse teste.

Ainda é necessário rodar o workflow no GitHub para validar o build Windows. Os testes físicos de captura GDI, mouse, SteamVR e Trinus Cardboard continuam pendentes. Nenhum push ou publicação externa foi feito.

## Build local no Windows

Consulte `README.md` para o build manual. Para usar os mesmos arquivos fixados pelo workflow, execute no PowerShell 7

```powershell
./tools/fetch-ffmpeg.ps1
./build-windows.ps1 -FfmpegPath '.build/ffmpeg/bin/ffmpeg.exe' -FfmpegNotices '.build/ffmpeg/notices'
```

Acrescente `-OpenVR` ao segundo comando para compilar o driver. Requer Python x64 com Tk e, para OpenVR, CMake e Visual Studio C++.
