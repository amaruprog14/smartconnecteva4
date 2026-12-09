"""Lanza dos canjes simultáneos del mismo código QR e imprime los dos resultados.

Sirve para demostrar, contra el servidor local o el de AWS, que una invitación solo se puede
usar una vez: de los dos canjes, uno responde PERMITIDO y el otro DENEGADO /
INVITACION_UTILIZADA.

Uso (no necesita Django ni el entorno virtual, solo Python 3):

    python scripts/canje_concurrente.py <url_base> <codigo_qr> <id_del_acceso>
    python scripts/canje_concurrente.py http://127.0.0.1:8000 "<codigo_qr>" 1

El código se obtiene al crear la invitación (POST /api/invitaciones/, campo codigo_qr). El
script no lo imprime. Cada canje cuenta para el límite CANJE_QR_THROTTLE (10/min por defecto).
"""
import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request


def canjear(url, codigo, acceso, barrera, resultados, indice):
    cuerpo = json.dumps({'codigo_qr': codigo, 'acceso': acceso}).encode()
    peticion = urllib.request.Request(url, data=cuerpo, method='POST',
                                      headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
    barrera.wait()  # Los dos hilos salen al mismo tiempo.
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(peticion, timeout=30) as respuesta:
            estado, texto = respuesta.status, respuesta.read().decode()
    except urllib.error.HTTPError as error:  # 400, 404 o 429 también traen un JSON.
        estado, texto = error.code, error.read().decode()
    except urllib.error.URLError as error:
        estado, texto = None, json.dumps({'error': str(error.reason)})
    try:
        datos = json.loads(texto)
    except ValueError:
        datos = {'respuesta': texto[:200]}
    resultados[indice] = (estado, datos, time.perf_counter() - inicio)


def main():
    parser = argparse.ArgumentParser(description='Dos canjes simultáneos del mismo código QR.')
    parser.add_argument('url_base', help='Por ejemplo http://127.0.0.1:8000 o https://3-90-1-2.sslip.io')
    parser.add_argument('codigo_qr', help='codigo_qr de la invitación (no se imprime)')
    parser.add_argument('acceso', type=int, help='id del punto de acceso de la invitación')
    args = parser.parse_args()

    url = args.url_base.rstrip('/') + '/api/accesos/invitacion/'
    barrera, resultados = threading.Barrier(2), [None, None]
    hilos = [threading.Thread(target=canjear, args=(url, args.codigo_qr, args.acceso, barrera, resultados, i))
             for i in range(2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    print(f'POST {url} x2 (acceso {args.acceso})')
    for numero, (estado, datos, segundos) in enumerate(resultados, start=1):
        print(f'Canje {numero}: HTTP {estado} en {segundos:.3f} s -> {json.dumps(datos, ensure_ascii=False)}')
    permitidos = sum(1 for estado, datos, _ in resultados if estado == 201 and datos.get('resultado') == 'PERMITIDO')
    print(f'PERMITIDOS: {permitidos} de 2 (lo esperado es 1).')
    return 0 if permitidos == 1 else 1


if __name__ == '__main__':
    sys.exit(main())
