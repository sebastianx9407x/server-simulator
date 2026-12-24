Current plan of this project is to mostly see how tcp/udp interact in a larger system. However for this project I want to progressively make this project go from 2 servers via my tcp/udp implementation to simulate a market eco system.

Roadmap:
1. Setup 2 namespaces with basic python clients/servers to talk to each other via tcp and udp. 
2. Convert each layer to c++ servers using standard libs
3.1 Begin implementation of udp on c++ server 
3.2 Begin implementation of tcp on c++ clients
3.1 Convert server to simple market exchange from ITCH replay that send message of {ORDER_TYPE, INSTRUMENT, PRICE, QUANTITY} to the clients
3.2 Convert clients to begin subcribing and keeping track of specific instruments. 
4.3 Change server to a full blown market exchange that keeps track of orders and full information
4.4 Change clients to begin entering orders, (not sure how whether they should use strategies or not)
4.5. Iterate on missing pieces of both ends to get a fully working eco system
5. Convert processes to vm's to further experiment with kernel bypass
6. Introduce kernel bypass to these namespaces

All in all a rough sketch plan of this project to explore multiple topics


End Goal Brain Stormed 


Market Exchange -(udp subscribing to market events)-> N Traders
Market Exchange -(tcp messaging to enter orders)-> N Traders

