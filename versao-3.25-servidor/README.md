# Larp Trinus 3.25 — servidor Linux Cardboard experimental

A interface Linux mantém a identidade visual do Larp. **Iniciar servidor** abre o serviço Cardboard na rede local. O cliente Larp para Android foi retirado do fluxo principal. O alvo é o Trinus Cardboard legado, incluindo o CB VR Lite. Este projeto é independente do fabricante.

## Como usar

1. Abra o AppImage no Arch. O arquivo precisa ter permissão de execução.
2. Conecte PC e celular à mesma rede confiável. O serviço usa a LAN, sem necessidade de internet externa. Ethernet no PC e Wi-Fi 5 GHz no celular costumam ajudar. Uma conexão USB tethering também pode funcionar como rede IP, mas pode compartilhar dados móveis.
3. Clique em **Iniciar servidor**. Abra o Trinus Cardboard no celular. A interface mostra descoberta, negociação e transmissão. Se a descoberta falhar, use **Rede → Configurar Cardboard** para informar o IPv4 do celular.
4. Em **Vídeo**, selecione a fonte. Para desktop comum, SBS duplica a imagem inteira para cada olho. Para uma fonte já estéreo, use a saída original (flat) ou SteamVR. Fake 3D desloca as imagens e não recupera profundidade real.
5. Em **Rastreamento**, use **Iniciar mouse** para permitir entrada relativa via /dev/uinput. **Recentralizar** redefine a referência na próxima amostra. **Parar mouse** encerra a entrada. O cursor do sistema permanece no PC e é excluído da captura quando o backend permite.
6. Use **Parar servidor** para fechar a sessão.

Perfil leve sugerido em Vídeo → Perfil Lite. O padrão usa 960 px, 30 FPS e JPEG 8. O botão Perfil baixa latência seleciona 60 FPS. Se houver instabilidade, reduza para 30 ou 20 FPS ou 640 px. Menor valor JPEG aumenta a qualidade e o tráfego. MJPEG não tem bitrate fixo. Aumente resolução/FPS gradualmente se a rede e o PC suportarem.

## Dependências

AppImage x86-64 inclui Python/Tk. São necessários FFmpeg com MJPEG e suporte ao backend de captura, bibliotecas do sistema compatíveis e FUSE para abertura direta. Em Wayland, a captura exige portal ScreenCast, PipeWire, GStreamer, PyGObject no `/usr/bin/python3` e autorização do usuário no portal. Para X11, use FFmpeg com x11grab. A seleção de monitor/janela X11 usa xrandr, xprop e xwininfo. O acesso a /dev/uinput depende das permissões locais; sem ele, a transmissão continua sem controle do mouse. O pacote não altera permissões nem configurações de rede do sistema.

## Compatibilidade e segurança

**A conexão completa com o aplicativo oficial ainda não foi validada.** Na versão 3.16, o cliente apresentou “No value for code”. A resposta std2 agora inclui `code` no formato observado no LinusTrinus. Nesse projeto público, o valor é um checksum SHA-1 em Base64 da referência enviada pelo cliente com o identificador padrão, seguido desse identificador. A implementação reproduz esse formato de negociação sem gerar chaves de compra ou ativar licenças. O significado proprietário completo do campo continua sem confirmação. O cliente pode exigir outros parâmetros ou autorização.

O transporte legado não fornece autenticação ou criptografia nesta implementação. Use apenas LAN confiável e restrinja as portas ao dispositivo/rede necessários. A captura pode expor conteúdo privado. O cursor de um jogo desenhado dentro da imagem não pode ser removido genericamente.

O arquivo Windows identificado anteriormente por metadados como Trinus Cardboard 2.2.0 não foi executado. A versão exata do cliente Android não foi confirmada. A documentação pública não fornece uma lista exaustiva por versão. Trinus VR para Daydream e outros produtos têm protocolos e requisitos diferentes.

## Inventário de recursos

| Recurso | Estado neste projeto |
| --- | --- |
| Conexão Wi-Fi / rede USB | Descoberta UDP e conexão TCP implementadas; IP manual. USB usa tethering configurado pelo usuário. Sem teste com o app oficial. |
| Vídeo desktop | X11, janela/monitor X11 e portal Wayland. MJPEG e cópia para ambos os olhos. Exclui cursor do sistema quando suportado. |
| Captura Game / General / Compatible | Há backends de captura do sistema, seleção de área e janela. Não há hook de DirectX ou equivalência exata aos modos Windows. |
| SBS e conversão | Saída original, duplicação, deslocamento Fake 3D e máscara opcional de interface com PNG/JPEG. A máscara exige regiões manuais. Sem profundidade real, shaders injetados ou ReShade. |
| Mouse e sensores | Orientação 3DoF de pacotes de 53 bytes, filtro de suavização, sensibilidade, ajuste automático, recentralização e mouse relativo opcional. Convenção dos eixos precisa de teste físico. Pacotes de 31 bytes não são interpretados. |
| Correção de lentes / rolagem | Solicitações de parâmetros ao cliente; efeito depende do aplicativo. Não há calibração óptica própria no servidor. |
| SteamVR | Driver OpenVR experimental incluído, registro explícito e saída de orientação 3DoF. A fonte captura uma área X11 do compositor já configurada. Sem validação em SteamVR real, display direto ou suporte garantido a jogos. |
| Perfis | Formatos de conversão por jogo e exportação/importação manual de configurações. Não há detecção/injeção automática no jogo. |
| Qualidade e desempenho | Resolução, FPS, qualidade JPEG e perfil Lite. Mantém o quadro mais recente para reduzir fila. A captura e a conversão usam uma única codificação JPEG. MJPEG por CPU; sem bitrate fixo ou encoder NVIDIA/AMF/QSV no protocolo implementado. |
| Posição 6DoF, mãos, controles VR | Não disponíveis neste transporte observado. Controles físicos locais continuam nativos; atalhos locais opcionais apenas com foco na janela. |
| Ativação, compras e outros produtos | Sem ativação de licença, integração de compra, Daydream, PSVR ou paridade comprovada com o servidor proprietário. |

## Evidências e referências

- [Página oficial Cardboard](https://www.trinusvirtualreality.com/trinus-cardboard/) descreve smartphone, sensores, lentes, rede/USB e SteamVR.
- [Suporte oficial](https://www.trinusvirtualreality.com/support/) descreve limitações do driver e necessidade de conteúdo SBS.
- [Downloads e licenciamento](https://www.trinusvirtualreality.com/downloads/) distinguem licença do servidor e cliente Lite.
- [Ajuda Trinus VR](https://trinusvr.com/trinus-vr-help/) e [conversão VR](https://trinusvr.com/vr-conversion-for-non-vr-games/) documentam recursos de outras variantes. Não comprovam que todos existiam no Cardboard 2.2.0.
- [LinusTrinus, sender.py](https://github.com/MyrikLD/LinusTrinus/blob/bc34a38e2b0d534b9a5396af1509d63877b8f75e/sender.py) e [sensor_client.py](https://github.com/MyrikLD/LinusTrinus/blob/bc34a38e2b0d534b9a5396af1509d63877b8f75e/sensor_client.py) serviram de referência para o formato observado. Aviso MIT em `linux/TRINUS-TRANSPORT-LICENSE.txt`.
- [Experiência USP](https://wiki.ime.usp.br/tutoriais:vr_no_linux_com_celular) relata uso do cliente CBVR Lite com Linux.

## Validação

Os testes automatizados cobrem a sessão Cardboard simulada por sockets locais, vídeo FFmpeg, formatos de saída, máscara, sensores sintéticos, validação de configuração e regressões do código anterior. A interface foi exercitada oculta para iniciar e parar o serviço. Nenhum teste substitui a conexão com o cliente oficial, validação de imagem e sensores no Redmi, captura autorizada no compositor ou teste real do SteamVR.

A versão anterior está preservada em `backup-antes-servidor.tar.gz` na pasta principal. O arquivo pode ser extraído em um diretório separado para recuperação.

## Código

A entrada do AppImage é `linux/cardboard_app.py`. O código antigo mantido na árvore de desenvolvimento serve aos testes de regressão e não participa do fluxo principal. Para executar testes a partir da árvore de desenvolvimento, use `python3 -m unittest discover -s tests`.


## Latência na versão 3.18

O vídeo X11 passa por uma única execução do FFmpeg. No Wayland, o portal entrega RGB ao codificador e a fila PipeWire descarta buffers antigos. A transmissão mantém apenas o JPEG mais recente, usa TCP_NODELAY e limita o buffer de envio. Um envio bloqueado por mais de um segundo encerra a sessão para evitar manter um quadro parcialmente enviado.

Os sensores são processados na thread de recepção, sem aguardar a atualização da janela. Pacotes completos já enfileirados são descartados em favor do mais recente. A suavização inicia em zero. O ajuste de sensibilidade continua opcional.

Na seção Vídeo, os valores locais mostram o tempo entre receber o JPEG codificado e iniciar o envio, a duração de sendall e o processamento local do sensor. Eles não incluem captura/decodificação no celular ou o tempo de trânsito completo.

### Medição local

Em três execuções sintéticas a 960 px, 30 FPS, JPEG 6 e entrada em tempo real, o primeiro quadro levou 4.707–4.794 ms no pipeline anterior e 100–230 ms no novo. Essa medida inclui inicialização dos processos e o custo de sondagem do FFmpeg anterior. Ela não mede a latência de cada quadro em jogo.

Em 200 amostras TCP loopback, envio do sensor até o dispositivo simulado teve mediana de 0,030 ms e percentil 95 de 0,053 ms. A medição usa o mesmo computador e um dispositivo simulado. O celular, Wi-Fi, compositor, jogo e visor ainda precisam de teste físico.

A máquina observada usa i5-7400, GTX 1060 e Wi-Fi de 5 GHz com taxa de enlace informada de 103,2 Mb/s e sinal de -61 dBm. A taxa de enlace não garante vazão disponível. MJPEG continua por CPU; NVENC H.264 exigiria suporte de protocolo confirmado no cliente. Nenhuma configuração global de rede foi alterada.

## Mouse e rotação na versão 3.19

Em **Rastreamento**, ajuste a escala de rotação em unidades relativas por radiano. O valor inicial 400 é uma escolha local herdada, sem equivalência numérica oficial confirmada. A conversão usa a diferença angular de yaw e pitch diretamente, sem ganho adaptativo por velocidade. O eixo Y pode ser invertido em **Opções do mouse**. Ao iniciar ou recentralizar, a próxima orientação recebida define a referência; amostras com saltos grandes são descartadas.

Use **Calibrar escala** informando o ângulo físico e o ângulo observado no jogo. A escala é multiplicada pela razão entre eles. Sensibilidade do jogo, aceleração do sistema e a forma de entrada do jogo influenciam a resposta. Teste em uma cena segura e ajuste gradualmente.

Os atalhos opcionais permitem pausar a conversão enquanto uma tecla estiver pressionada e alternar um botão do mouse. Selecione explicitamente o teclado em Opções do mouse. O acesso não exclusivo a /dev/input/event* exige permissão de leitura; reinicie o servidor após alterar os atalhos. Nenhuma permissão global é alterada. Os padrões locais sugeridos são 5 e 6, com botão direito, e os atalhos começam desativados.

A documentação do Trinus descreve Rotation Scale, inversão Y, alternância de botão e Cursor View. A janela ampliada central do Cursor View não foi implementada; a pausa opcional cobre apenas a suspensão da rotação. A documentação consultada descreve VR Conversion para PSVR e não confirma os valores internos do Cardboard. Veja https://trinusvr.com/vr-conversion-for-non-vr-games/#mouse-options . A resposta no telefone e no jogo ainda exige validação física.

## Ajuda
A aba Ajuda inclui Primeiros passos para a conexão com o Trinus Cardboard, links oficiais e indicadores de conexão. O endereço do APK foi verificado no site do fabricante.

## Modo Game
Em Vídeo, Aplicar modo Game define 960 px, 60 FPS, JPEG 7 e suavização zero. Reinicie o servidor para aplicar ao vídeo ativo. MJPEG tem tráfego variável conforme a imagem. Os demais ajustes e perfis permanecem disponíveis.

## Imagem Cardboard e duplicação
Para desktop comum, flat envia uma única imagem inteira. O cliente Trinus é responsável pela projeção por olho e pela correção de lentes. Perfis antigos mono/sbs são tratados como flat no transporte Cardboard. Fake é uma conversão experimental de duas vistas e pode produzir duplicação se o cliente interpretar a textura inteira; use flat no celular com Trinus Cardboard. SteamVR preserva a textura capturada sem duplicação adicional. Não há código do renderizador oficial neste projeto para validar UVs, viewports, curvatura ou óptica do aplicativo.

## Mouse e orientação

A fonte padrão é **headview**. Ela normaliza o quaternion recebido do Cardboard e calcula a rotação horizontal em torno do eixo vertical do visor e a inclinação em torno do eixo horizontal. A análise estática do APK público do Trinus encontrou conversões e escalas diferentes nos campos Euler conforme o modo de sensor. Por isso, o caminho padrão evita interpretar esses campos diretamente como radianos. O modo Euler legado e a opção quaternion anterior continuam disponíveis em Opções do mouse.

O mapeamento headview é uma aproximação baseada no cliente público analisado. Outras versões ou modos de sensor podem emitir convenções diferentes. A posição neutra é definida na primeira amostra após iniciar ou recentralizar. Inverta X ou Y se a orientação física estiver trocada. A pose destinada ao driver VR permanece em um caminho separado.

A suavização padrão local é 25%, com resposta ajustada pelo intervalo entre amostras. A conversão é linear, sem aceleração por velocidade. O compositor ou o jogo ainda podem aplicar sua própria aceleração. Os perfis de vídeo não alteram mais a suavização do mouse.

Testes sintéticos cobrem direções, cruzamento de ±180°, giros rápidos, ruído e recentralização. A criação do dispositivo uinput e um evento relativo zero foram verificados neste Linux. Movimento físico, sinais dos eixos e sensibilidade no jogo ainda exigem teste com o celular.

## Diagnóstico do mouse na versão 3.24

Em Rastreamento, inicie o servidor e mova o celular. A seção mostra quantos pacotes chegaram, se Euler e quaternion variaram nos últimos dois segundos e quantos eventos relativos foram enviados ao dispositivo virtual. Se Euler estiver sem variação, experimente quaternion em Opções do mouse e ajuste a inversão dos eixos. Os campos são validados independentemente para que um quaternion inválido não descarte um Euler válido.

O contador confirma a entrega ao backend local quando ele está ativo. A resposta do jogo e a orientação física dos eixos ainda dependem de teste no celular. A suavização e a escala permanecem ajustáveis.


## Verificação da versão 3.25

Os testes sintéticos cobrem quaternion escalado, direções, passagem por ±180°, suavização, recebimento TCP e saída de mouse simulada. O backend Linux usa /dev/uinput e só é aberto ao ativar o mouse. O servidor continua enviando uma imagem monoscópica inteira em flat. A projeção por olho e a distorção pertencem ao cliente oficial, cujo renderizador não está disponível para teste.

Para testar, inicie o servidor, conecte o Trinus Cardboard na mesma rede, ative Iniciar mouse em Rastreamento e mova o celular. Use Recentralizar com o visor na posição confortável. Observe os contadores de pacotes e eventos e ajuste Inverter X/Y e escala se necessário. Confirme que o aplicativo não está em modo simulado. Nenhum teste físico de orientação, latência, lentes ou SteamVR foi realizado nesta atualização. A compatibilidade completa com o cliente oficial não foi comprovada.
