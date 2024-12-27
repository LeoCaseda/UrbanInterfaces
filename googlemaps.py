import tkinter as tk
from tkhtmlview import HTMLLabel

class GoogleMapsApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Google Maps en Tkinter")
        self.root.geometry("800x600")

        # Panel principal para el mapa
        self.map_panel = tk.Frame(self.root, bg="white", width=800, height=600)
        self.map_panel.pack(fill=tk.BOTH, expand=True)

        # Crear un widget HTML con Google Maps
        self.display_google_map()

    def display_google_map(self):
        # Reemplaza 'YOUR_API_KEY' con tu clave de API de Google Maps
        api_key = "YOUR_API_KEY"

        # Código HTML para mostrar un mapa con Google Maps
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <script src="https://maps.googleapis.com/maps/api/js?key={api_key}"></script>
            <script>
                function initMap() {{
                    var mapOptions = {{
                        center: {{lat: -34.6037, lng: -58.3816}},  // Ubicación inicial: Buenos Aires
                        zoom: 12
                    }};
                    var map = new google.maps.Map(document.getElementById("map"), mapOptions);
                }}
            </script>
        </head>
        <body onload="initMap()">
            <div id="map" style="width: 100%; height: 100%;"></div>
        </body>
        </html>
        """

        # Usar HTMLLabel para incrustar el mapa en el Canvas
        map_label = HTMLLabel(self.map_panel, html=html_content)
        map_label.pack(fill=tk.BOTH, expand=True)

# Crear la aplicación
if __name__ == "__main__":
    root = tk.Tk()
    app = GoogleMapsApp(root)
    root.mainloop()
